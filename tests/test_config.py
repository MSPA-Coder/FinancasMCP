from financas_mcp.config import _montar


def test_caminho_de_chave_container_e_especifico_do_ambiente(monkeypatch):
    dados = {
        "ambientes": {
            "local": {"sistemas": {"cb": {"porta": 5202, "banco": "cb", "usuario": "leitura", "senha": "sintetica"}}},
            "producao": {
                "ssh": {"host": "qa.invalid", "usuario": "qa", "chave": r"C:\Users\qa\key", "chave_do_host": "ssh-ed25519 AAAA"},
                "sistemas": {"cb": {"porta": 5202, "banco": "cb", "usuario": "leitura", "senha": "sintetica"}},
            },
        },
    }
    monkeypatch.setenv("FINANCAS_MCP_CONTAINER_SSH_KEY_PRODUCAO", "/run/ssh/financas.key")

    ambientes = dados["ambientes"]
    assert _montar(dados, "local").ssh is None
    assert _montar(dados, "producao").ssh.chave == "/run/ssh/financas.key"
    assert _montar(dados, "producao").ssh.chave_do_host == "ssh-ed25519 AAAA"
    assert ambientes["producao"]["ssh"]["chave"] == r"C:\Users\qa\key"


def test_caminho_host_da_chave_permanece_sem_override(monkeypatch):
    monkeypatch.delenv("FINANCAS_MCP_CONTAINER_SSH_KEY_PRODUCAO", raising=False)
    dados = {
        "ambientes": {
            "producao": {
                "ssh": {"host": "qa.invalid", "usuario": "qa", "chave": r"C:\Users\qa\key", "chave_do_host": "ssh-ed25519 AAAA"},
                "sistemas": {"cb": {"porta": 5202, "banco": "cb", "usuario": "leitura", "senha": "sintetica"}},
            },
        },
    }

    assert _montar(dados, "producao").ssh.chave == r"C:\Users\qa\key"
