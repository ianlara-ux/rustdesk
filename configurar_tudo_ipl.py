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
PASTA_FLUTTER_LIB = Path("flutter/lib")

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

    # 1. Servidor padrão oculto (RENDEZVOUS_SERVERS)
    c, n1 = re.subn(
        r'pub const RENDEZVOUS_SERVERS: &\[&str\] = &\[[^\]]*\];',
        f'pub const RENDEZVOUS_SERVERS: &[&str] = &["{SERVIDOR_ID_RELAY}"];',
        c,
        count=1,
    )
    if n1 == 0:
        print("[ERRO] Não encontrou RENDEZVOUS_SERVERS no config.rs")
        sys.exit(1)

    # 2. Key padrão oculta (RS_PUB_KEY)
    c, n2 = re.subn(
        r'pub const RS_PUB_KEY: &str = "[^"]*";',
        f'pub const RS_PUB_KEY: &str = "{KEY_SERVIDOR}";',
        c,
        count=1,
    )
    if n2 == 0:
        print("[ERRO] Não encontrou RS_PUB_KEY no config.rs")
        sys.exit(1)

    # 3. Senha permanente fixa (get_preset_password_storage_and_salt)
    padrao_senha = re.compile(
        r'(?P<ind>[ \t]*)pub\s+fn\s+get_preset_password_storage_and_salt\s*\(\s*\)\s*->\s*\(String,\s*String\)\s*\{[^}]*\}',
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

    # 4. Bloquear alteração de senha permanente no backend
    padrao_disable = re.compile(
        r'(?P<ind>[ \t]*)pub\s+fn\s+is_disable_change_permanent_password\s*\(\s*\)\s*->\s*bool\s*\{[^}]*\}',
        re.DOTALL,
    )
    if padrao_disable.search(c):
        c = padrao_disable.sub(
            lambda m: (
                f'{m.group("ind")}pub fn is_disable_change_permanent_password() -> bool {{\n'
                f'{m.group("ind")}    /* IPL_LOCK_PASS */ true\n'
                f'{m.group("ind")}}}'
            ),
            c,
            count=1,
        )

    # 5. Forçar "Utilizar senha permanente" em TODAS as funções get_option do config.rs
    padrao_opt = re.compile(
        r'(?P<ind>[ \t]*)pub\s+fn\s+get_option\s*\(\s*k:\s*&str\s*\)\s*->\s*String\s*\{',
        re.MULTILINE,
    )
    if "/* IPL_VERIFICATION_METHOD */" not in c:
        c, n_opt = padrao_opt.subn(
            lambda m: (
                f'{m.group(0)}\n'
                f'{m.group("ind")}    /* IPL_VERIFICATION_METHOD */\n'
                f'{m.group("ind")}    if k == "verification-method" {{\n'
                f'{m.group("ind")}        return "use-permanent-password".to_owned();\n'
                f'{m.group("ind")}    }}'
            ),
            c,
        )
        if n_opt == 0:
            print("[ERRO] Não encontrou pub fn get_option no config.rs")
            sys.exit(1)

    ARQUIVO_CONFIG.write_text(c, encoding="utf-8")


def ocultar_botao_senha_flutter():
    """Oculta o botão 'Set permanent password' na tela de Segurança do Flutter."""
    arquivo_desktop = Path("flutter/lib/desktop/pages/desktop_setting_page.dart")
    if not arquivo_desktop.exists():
        print(f"[AVISO] {arquivo_desktop} não encontrado.")
        return False

    txt = arquivo_desktop.read_text(encoding="utf-8")
    if "/* IPL_HIDE_PERM_BTN */" in txt:
        return True

    novo_txt, n = re.subn(
        r"if\s*\(\s*usePassword\s*&&\s*!isChangePermanentPasswordDisabled\(\)\s*\)",
        "if (false /* IPL_HIDE_PERM_BTN */)",
        txt,
        count=1,
    )
    if n > 0:
        arquivo_desktop.write_text(novo_txt, encoding="utf-8")
        print(f"[INFO] Botão ocultado em: {arquivo_desktop}")
        return True

    return False


def aplicar_workflow_apenas_windows():
    if not ARQUIVO_WORKFLOW.exists():
        print(f"[ERRO] {ARQUIVO_WORKFLOW} não encontrado.")
        sys.exit(1)

    conteudo = ARQUIVO_WORKFLOW.read_text(encoding="utf-8")
    usa_crlf = "\r\n" in conteudo
    texto = conteudo.replace("\r\n", "\n")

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


def verificar_tudo(apenas_config=False, botao_ocultado=False):
    print("\n================ VERIFICAÇÃO FINAL ================")
    c = ARQUIVO_CONFIG.read_text(encoding="utf-8")
    checks = [
        ("Senha permanente = ipL130713", f'storage = "{SENHA_PERMANENTE}".to_owned();' in c),
        ("Somente senha permanente (get_option)", "/* IPL_VERIFICATION_METHOD */" in c),
        ("Troca de senha travada no backend", "/* IPL_LOCK_PASS */ true" in c),
        ("Botão ocultado na interface Flutter", botao_ocultado),
        ("Servidor padrão oculto (RENDEZVOUS_SERVERS)", f'RENDEZVOUS_SERVERS: &[&str] = &["{SERVIDOR_ID_RELAY}"];' in c),
        ("Key padrão oculta (RS_PUB_KEY)", f'RS_PUB_KEY: &str = "{KEY_SERVIDOR}";' in c),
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
    botao_ok = ocultar_botao_senha_flutter()
    if not apenas_config:
        aplicar_workflow_apenas_windows()
    verificar_tudo(apenas_config=apenas_config, botao_ocultado=botao_ok)
