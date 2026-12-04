from pathlib import Path
import re
import sys

# ================= CONFIGURAÇÕES IPL =================
SENHA_PERMANENTE = "ipL130713"
SERVIDOR_ID_RELAY = "cc210cc111e1.sn.mynetname.net"
KEY_SERVIDOR = "+DOW7iq7wtk+jckkBJbQJ6CqasRmoRD3TJZV0IoZEv4="
# =====================================================

ARQUIVO_CONFIG = Path("libs/hbb_common/src/config.rs")
ARQUIVO_WORKFLOW = Path(".github/workflows/flutter-build.yml")

JOBS_DESATIVAR = {
    "generate-sbom",
    "build-for-windows-sciter",
    "build-rustdesk-ios",
    "build-for-macOS",
    "publish_unsigned",
    "build-rustdesk-android",
    "build-rustdesk-android-universal",
    "build-rustdesk-linux",
    "build-rustdesk-linux-riscv64",
    "build-rustdesk-linux-sciter",
    "build-appimage",
    "build-flatpak",
}


def aplicar_config_rs():
    if not ARQUIVO_CONFIG.exists():
        print(f"[ERRO] {ARQUIVO_CONFIG} não encontrado. Rode: git submodule update --init --recursive")
        sys.exit(1)

    c = ARQUIVO_CONFIG.read_text(encoding="utf-8")

    # 1. Servidor de ID padrão (RENDEZVOUS_SERVERS)
    c, n1 = re.subn(
        r'pub const RENDEZVOUS_SERVERS: &\[&str\] = &\[".*?"\];',
        f'pub const RENDEZVOUS_SERVERS: &[&str] = &["{SERVIDOR_ID_RELAY}"];',
        c,
        count=1,
    )
    if n1 == 0:
        print("[ERRO] Não encontrou RENDEZVOUS_SERVERS no config.rs")
        sys.exit(1)

    # 2. Key padrão (RS_PUB_KEY)
    c, n2 = re.subn(
        r'pub const RS_PUB_KEY: &str = ".*?";',
        f'pub const RS_PUB_KEY: &str = "{KEY_SERVIDOR}";',
        c,
        count=1,
    )
    if n2 == 0:
        print("[ERRO] Não encontrou RS_PUB_KEY no config.rs")
        sys.exit(1)

    # 3. Senha permanente fixa (get_preset_password_storage_and_salt)
    padrao_senha = re.compile(
        r'(?P<ind>[ \t]*)pub\s+fn\s+get_preset_password_storage_and_salt\s*\(\s*\)\s*->\s*\(String,\s*String\)\s*\{.*?\}',
        re.DOTALL,
    )
    m_senha = padrao_senha.search(c)
    if not m_senha:
        print("[ERRO] Não encontrou get_preset_password_storage_and_salt no config.rs")
        sys.exit(1)
    ind = m_senha.group("ind")
    novo_senha = (
        f'{ind}pub fn get_preset_password_storage_and_salt() -> (String, String) {{\n'
        f'{ind}    let hard_settings = HARD_SETTINGS.read().unwrap();\n'
        f'{ind}    let mut storage = hard_settings.get("password").cloned().unwrap_or_default();\n'
        f'{ind}    let salt = hard_settings.get("salt").cloned().unwrap_or_default();\n'
        f'{ind}    if storage.is_empty() {{\n'
        f'{ind}        storage = "{SENHA_PERMANENTE}".to_owned();\n'
        f'{ind}    }}\n'
        f'{ind}    (storage, salt)\n'
        f'{ind}}}'
    )
    c = padrao_senha.sub(lambda _: novo_senha, c, count=1)

    # 4. Remover botão e função de alterar senha permanente
    padrao_disable = re.compile(
        r'(?P<ind>[ \t]*)pub\s+fn\s+is_disable_change_permanent_password\s*\(\s*\)\s*->\s*bool\s*\{.*?\}',
        re.DOTALL,
    )
    m_dis = padrao_disable.search(c)
    if not m_dis:
        print("[ERRO] Não encontrou is_disable_change_permanent_password no config.rs")
        sys.exit(1)
    ind_d = m_dis.group("ind")
    novo_disable = (
        f'{ind_d}pub fn is_disable_change_permanent_password() -> bool {{\n'
        f'{ind_d}    true\n'
        f'{ind_d}}}'
    )
    c = padrao_disable.sub(lambda _: novo_disable, c, count=1)

    # 5. Forçar "Utilizar senha permanente", Servidor ID, Servidor Relay e Key em get_option
    padrao_opt = re.compile(
        r'(?P<ind>[ \t]*)pub\s+fn\s+get_option\s*\(\s*k:\s*&str\s*\)\s*->\s*String\s*\{.*?(?P<tail>get_or\(\s*&OVERWRITE_SETTINGS,)',
        re.DOTALL,
    )
    m_opt = padrao_opt.search(c)
    if not m_opt:
        print("[ERRO] Não encontrou Config::get_option no config.rs")
        sys.exit(1)
    ind_o = m_opt.group("ind")
    tail = m_opt.group("tail")
    novo_opt = (
        f'{ind_o}pub fn get_option(k: &str) -> String {{\n'
        f'{ind_o}    match k {{\n'
        f'{ind_o}        "verification-method" => return "use-permanent-password".to_owned(),\n'
        f'{ind_o}        "custom-rendezvous-server" => return "{SERVIDOR_ID_RELAY}".to_owned(),\n'
        f'{ind_o}        "relay-server" => return "{SERVIDOR_ID_RELAY}".to_owned(),\n'
        f'{ind_o}        "key" => return "{KEY_SERVIDOR}".to_owned(),\n'
        f'{ind_o}        _ => {{}}\n'
        f'{ind_o}    }}\n'
        f'{ind_o}    {tail}'
    )
    c = padrao_opt.sub(lambda _: novo_opt, c, count=1)

    ARQUIVO_CONFIG.write_text(c, encoding="utf-8")


def aplicar_workflow_apenas_windows():
    if not ARQUIVO_WORKFLOW.exists():
        print(f"[ERRO] {ARQUIVO_WORKFLOW} não encontrado.")
        sys.exit(1)

    conteudo = ARQUIVO_WORKFLOW.read_text(encoding="utf-8")
    usa_crlf = "\r\n" in conteudo
    texto = conteudo.replace("\r\n", "\n")

    # 1. Desativa todos os outros sistemas (mantém apenas Windows Flutter)
    linhas = texto.splitlines()
    novas = []
    em_jobs = False
    desativar_atual = False
    if_inserido = False

    for linha in linhas:
        if linha == "jobs:":
            em_jobs = True
            novas.append(linha)
            continue

        if em_jobs:
            m = re.match(r"^  ([a-zA-Z0-9_-]+):\s*$", linha)
            if m:
                desativar_atual = m.group(1) in JOBS_DESATIVAR
                if_inserido = False
                novas.append(linha)
                if desativar_atual:
                    novas.append("    if: false")
                    if_inserido = True
                continue

            if desativar_atual and if_inserido and re.match(r"^    if:\s+", linha):
                continue

        novas.append(linha)

    texto = "\n".join(novas) + "\n"

    # 2. Garante que o build do Windows rode este script após o Checkout
    passo_ipl = (
        "      - name: Aplicar configuracoes IPL\n"
        "        run: python configurar_tudo_ipl.py --apenas-config\n"
    )
    if "python configurar_tudo_ipl.py --apenas-config" not in texto:
        padrao_checkout_win = re.compile(
            r"(  build-for-windows-flutter:.*?      - name: Checkout source code\n"
            r"        uses: actions/checkout@[^\n]+\n"
            r"        with:\n"
            r"(?:          [^\n]+\n)+)",
            re.DOTALL,
        )
        m_win = padrao_checkout_win.search(texto)
        if not m_win:
            print("[ERRO] Não encontrou o Checkout de build-for-windows-flutter no workflow.")
            sys.exit(1)
        texto = texto[: m_win.end()] + "\n" + passo_ipl + texto[m_win.end() :]

    if usa_crlf:
        texto = texto.replace("\n", "\r\n")

    ARQUIVO_WORKFLOW.write_text(texto, encoding="utf-8")


def verificar_tudo(apenas_config=False):
    print("\n================ VERIFICAÇÃO FINAL ================")
    c = ARQUIVO_CONFIG.read_text(encoding="utf-8")
    checks = [
        ("Senha permanente = ipL130713", f'storage = "{SENHA_PERMANENTE}".to_owned();' in c),
        ("Somente senha permanente", '"verification-method" => return "use-permanent-password".to_owned(),' in c),
        ("Botão/troca de senha bloqueado", "pub fn is_disable_change_permanent_password() -> bool {\n        true\n    }" in c),
        ("Servidor de ID configurado", f'RENDEZVOUS_SERVERS: &[&str] = &["{SERVIDOR_ID_RELAY}"];' in c and f'"custom-rendezvous-server" => return "{SERVIDOR_ID_RELAY}".to_owned(),' in c),
        ("Servidor Relay configurado", f'"relay-server" => return "{SERVIDOR_ID_RELAY}".to_owned(),' in c),
        ("Key configurada", f'RS_PUB_KEY: &str = "{KEY_SERVIDOR}";' in c and f'"key" => return "{KEY_SERVIDOR}".to_owned(),' in c),
    ]

    if not apenas_config:
        w = ARQUIVO_WORKFLOW.read_text(encoding="utf-8")
        checks.append(("Workflow roda script IPL no build Windows", "python configurar_tudo_ipl.py --apenas-config" in w))
        checks.append(("Outros sistemas desativados (if: false)", w.count("    if: false") >= 10))

    tudo_ok = True
    for nome, passou in checks:
        status = "[OK]" if passou else "[FALHA]"
        print(f"  {status} {nome}")
        if not passou:
            tudo_ok = False

    print("===================================================")
    if not tudo_ok:
        sys.exit(1)
    print("Tudo verificado e pronto para compilar!")


if __name__ == "__main__":
    apenas_config = "--apenas-config" in sys.argv
    aplicar_config_rs()
    if not apenas_config:
        aplicar_workflow_apenas_windows()
    verificar_tudo(apenas_config=apenas_config)
