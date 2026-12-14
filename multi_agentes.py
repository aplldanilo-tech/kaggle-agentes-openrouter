# Multi-Agentes OpenRouter - Arquiteto -> Programador (executa em /kaggle/working) -> Revisor
# CORRIGIDO: normaliza a chave do secret (remove aspas/espacos colados, causa comum do 401),
# diagnostico claro de erro HTTP da OpenRouter e GOAL de teste ja preenchido.
import os, re, sys, subprocess
from pathlib import Path
import requests

GOAL = "Crie um script Python que soma os numeros de 1 a 100, imprime o resultado (5050 esperado) e uma explicacao breve do laco, e salva o resultado em resultado.txt"
MODEL = os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")
BASE = Path("/kaggle/working") if Path("/kaggle/working").exists() else Path(".")
WORKDIR = BASE / "agentes"
WORKDIR.mkdir(parents=True, exist_ok=True)

def _clean_key(key):
    if not key:
        return None
    k = str(key).strip().strip('"').strip("'").strip()
    if k.lower().startswith("bearer "):
        k = k[7:].strip()
    return k or None

def get_api_key():
    key = _clean_key(os.environ.get("OPENROUTER_API_KEY"))
    if key:
        return key
    try:
        from kaggle_secrets import UserSecretsClient
        return _clean_key(UserSecretsClient().get_secret("OPENROUTER_API_KEY"))
    except Exception:
        return None

API_KEY = get_api_key()
if API_KEY:
    print(f"Chave OpenRouter: OK (len={len(API_KEY)}, prefixo={API_KEY[:9]}...)")
else:
    print("Chave OpenRouter: NAO definida (adicione o secret OPENROUTER_API_KEY)")

HINTS = {
    401: "chave ausente ou invalida - confira o secret OPENROUTER_API_KEY (sem aspas/espacos extras)",
    403: "acesso negado - chave sem permissao para este modelo",
    404: "modelo nao encontrado - confira OPENROUTER_MODEL",
    429: "rate limit / saldo - aguarde e tente de novo",
}

def call_llm(system, user, temperature=0.2, max_tokens=2500):
    r = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json", "X-Title": "multi-agentes"},
        json={"model": MODEL, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "temperature": temperature, "max_tokens": max_tokens},
        timeout=180,
    )
    try:
        r.raise_for_status()
    except requests.HTTPError as e:
        status = r.status_code
        body = (r.text or "")[:800]
        hint = HINTS.get(status, "erro inesperado da OpenRouter")
        print(f"ERRO OpenRouter HTTP {status}: {hint}")
        print("Resposta:", body)
        raise RuntimeError(f"OpenRouter HTTP {status} ({hint}): {body[:300]}") from e
    return r.json()["choices"][0]["message"]["content"]

def extract_code(text):
    m = re.search(r"```(?:python)?\s*(.*?)```", text, re.S)
    return m.group(1).strip() if m else text.strip()

def arquiteto(goal):
    return call_llm("Voce e o Arquiteto. Responda em portugues, conciso: objetivo, passos, libs e criterios de sucesso.", goal)

def programador(plano, erro_anterior=""):
    prompt = f"Plano:\n{plano}"
    if erro_anterior:
        prompt += f"\n\nO codigo anterior falhou com:\n{erro_anterior}\nCorrija e reenvie."
    prompt += "\n\nEscreva SOMENTE o codigo Python completo, num bloco ```python, usando apenas a biblioteca padrao."
    return extract_code(call_llm("Voce e o Programador. So codigo, sem explicacoes.", prompt))

def executar(codigo, nome="script.py"):
    path = WORKDIR / nome
    path.write_text(codigo, encoding="utf-8")
    proc = subprocess.run([sys.executable, str(path)], cwd=WORKDIR, capture_output=True, text=True, timeout=300)
    return proc.returncode, proc.stdout[-20000:], proc.stderr[-20000:]

def revisor(goal, plano, codigo, stdout, stderr, rc):
    texto = call_llm(
        "Voce e o Revisor. Responda em portugues com no maximo 4000 caracteres: o que foi feito, se atendeu ao objetivo, erros e proximos passos.",
        f"Objetivo:\n{goal}\n\nPlano:\n{plano}\n\nCodigo:\n{codigo}\n\nReturncode: {rc}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}",
    )
    return texto[:4000]

def run_pipeline(goal, tentativas=2):
    print("=== 1. ARQUITETO ===")
    plano = arquiteto(goal)
    print(plano, "\n")
    erro = ""
    codigo, stdout, stderr, rc = "", "", "", -1
    for i in range(1, tentativas + 1):
        print(f"=== 2. PROGRAMADOR (tentativa {i}) ===")
        codigo = programador(plano, erro)
        print(codigo, "\n")
        print("=== EXECUTANDO ===")
        rc, stdout, stderr = executar(codigo)
        print("STDOUT:", stdout)
        if rc != 0:
            print("STDERR:", stderr)
            erro = stderr or stdout
            continue
        break
    print("\n=== 3. REVISOR ===")
    resumo = revisor(goal, plano, codigo, stdout, stderr, rc)
    print(resumo)
    return {"plano": plano, "codigo": codigo, "stdout": stdout, "stderr": stderr, "returncode": rc, "revisao": resumo}

if not API_KEY:
    print("Defina o secret OPENROUTER_API_KEY para rodar os agentes.")
else:
    resultado = run_pipeline(GOAL)
