#!/usr/bin/env python3
"""Agente Supervisor Partelli, Fase 1: verificação dos painéis pelo histórico Git.

Para cada painel de paineis.json:
  1. idade do dado (campo de data do JSON publicado no ramo principal);
  2. variação de uma métrica contra a versão anterior do mesmo arquivo (trava de 40%);
  3. contagem de itens que deveriam estar vazios (ex.: UFs com erro).
Painéis que só podem ser vistos pelo GitHub Actions saem com status "ACTIONS" para o
agente completar com as ferramentas do GitHub (lista em workflows_actions).

Uso: python3 verificar.py [--pasta /tmp/supervisor] [--saida resultado.json]
Somente biblioteca padrão. Não precisa de credencial: lê os repositórios por git.
Não altera nenhum repositório: só clona/atualiza cópias locais em --pasta.
"""
import argparse, json, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
AQUI = os.path.dirname(os.path.abspath(__file__))
VERDE, AMARELO, VERMELHO, CINZA, ACTIONS = "VERDE", "AMARELO", "VERMELHO", "SEM_DADO", "ACTIONS"


def git(repo_dir, *args, check=True):
    r = subprocess.run(["git", "-C", repo_dir, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {r.stderr.strip()[:200]}")
    return r.stdout


def preparar(nome, url, pasta):
    """Clona (sem baixar blobs antigos) ou atualiza a cópia local; devolve o caminho."""
    destino = os.path.join(pasta, nome)
    if os.path.isdir(os.path.join(destino, ".git")):
        git(destino, "fetch", "-q", "origin", "+refs/heads/*:refs/remotes/origin/*")
    else:
        os.makedirs(pasta, exist_ok=True)
        r = subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", url, destino], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"clone de {nome} falhou: {r.stderr.strip()[:200]}")
    return destino


def ler_json_git(repo_dir, ref, caminho):
    return json.loads(git(repo_dir, "show", f"{ref}:{caminho}"))


def pegar(obj, caminho):
    """Valor no caminho pontuado; '*' soma todos os itens (bool conta 1)."""
    partes = caminho.split(".")
    def rec(o, i):
        if i == len(partes):
            if isinstance(o, bool):
                return 1 if o else 0
            return o if isinstance(o, (int, float)) else None
        p = partes[i]
        if p == "*":
            itens = o.values() if isinstance(o, dict) else (o if isinstance(o, list) else [])
            vals = [rec(x, i + 1) for x in itens]
            vals = [v for v in vals if v is not None]
            return sum(vals) if vals else None
        if isinstance(o, dict):
            return rec(o.get(p), i + 1) if p in o else None
        if isinstance(o, list) and p.isdigit() and int(p) < len(o):
            return rec(o[int(p)], i + 1)
        return None
    return rec(obj, 0)


def pegar_bruto(obj, caminho):
    for p in caminho.split("."):
        if not isinstance(obj, dict) or p not in obj:
            return None
        obj = obj[p]
    return obj


def ler_data(txt):
    """Aceita ISO (com ou sem fuso), AAAA-MM-DD e DD/MM/AAAA [HH:MM]. Sem fuso: Brasília."""
    if not txt:
        return None
    s = str(txt).strip().replace("Z", "+00:00")
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=BRT)
        except ValueError:
            pass
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=BRT)
    except ValueError:
        return None


def status_idade(horas, max_horas):
    if horas is None:
        return CINZA
    if horas <= max_horas:
        return VERDE
    return AMARELO if horas <= 2 * max_horas else VERMELHO


def verificar_painel(p, repos, agora, limite):
    r = {k: p.get(k) for k in ("painel", "site", "robo", "agenda", "nota")}
    r = {k: v for k, v in r.items() if v}
    r["alertas"] = []
    if "actions" in p:
        r.update(status=ACTIONS, actions=p["actions"], max_horas=p["max_horas"])
        return r
    rd = repos.get(p["repo"])
    if isinstance(rd, Exception) or rd is None:
        r.update(status=CINZA, alertas=[f"repositório {p['repo']} indisponível: {rd}"])
        return r
    ref = f"origin/{p.get('ramo', 'main')}"
    if p.get("commit_mais_recente"):
        if not git(rd, "rev-parse", "--verify", "-q", ref, check=False).strip():
            r.update(status=CINZA, alertas=[f"ramo {p.get('ramo')} não existe no GitHub: dados não publicados lá"])
            return r
        quando = ler_data(git(rd, "log", "-1", "--format=%cI", ref).strip())
    else:
        try:
            atual = ler_json_git(rd, ref, p["arquivo"])
        except (RuntimeError, ValueError) as e:
            r.update(status=VERMELHO, alertas=[f"arquivo {p['arquivo']} ausente ou ilegível: {e}"])
            return r
        quando = ler_data(pegar_bruto(atual, p["campo_data"]))
        if quando is None:
            r["alertas"].append(f"campo de data '{p['campo_data']}' ausente")
        # variação contra a versão anterior do arquivo
        if p.get("metrica"):
            hist = git(rd, "log", "-2", "--format=%H", ref, "--", p["arquivo"]).split()
            vn = pegar(atual, p["metrica"])
            r["metrica"] = {"caminho": p["metrica"], "atual": vn}
            if len(hist) == 2:
                try:
                    va = pegar(ler_json_git(rd, hist[1], p["arquivo"]), p["metrica"])
                except (RuntimeError, ValueError):
                    va = None
                r["metrica"]["anterior"] = va
                if va and vn is not None:
                    var = vn / va - 1
                    r["metrica"]["variacao_pct"] = round(100 * var, 1)
                    if abs(var) > limite:
                        r["alertas"].append(f"variação suspeita de {100 * var:+.1f}% em {p['metrica']} ({va:,.0f} -> {vn:,.0f})")
                elif va and vn is None:
                    r["alertas"].append(f"métrica {p['metrica']} sumiu (antes {va:,.0f})")
        if p.get("contar_vazio"):
            itens = pegar_bruto(atual, p["contar_vazio"]) or {}
            if itens:
                r["alertas"].append(f"{len(itens)} item(ns) em '{p['contar_vazio']}': {', '.join(list(itens)[:10])}")
    horas = round((agora - quando).total_seconds() / 3600, 1) if quando else None
    st = status_idade(horas, p["max_horas"])
    if st == VERDE and r["alertas"]:
        st = AMARELO
    r.update(status=st, dado_de=quando.astimezone(BRT).strftime("%d/%m/%Y %H:%M") if quando else None,
             idade_horas=horas, max_horas=p["max_horas"])
    if horas is not None and horas > p["max_horas"]:
        r["alertas"].insert(0, f"dado com {horas / 24:.1f} dias; o esperado é até {p['max_horas'] / 24:.1f} dias ({p.get('agenda', '')})")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pasta", default=os.path.join(os.environ.get("TMPDIR", "/tmp"), "supervisor_repos"))
    ap.add_argument("--config", default=os.path.join(AQUI, "paineis.json"))
    ap.add_argument("--saida", default="-")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    repos = {}
    for nome, url in cfg["repositorios"].items():
        try:
            repos[nome] = preparar(nome, url, a.pasta)
        except Exception as e:  # um repositório fora não impede os demais
            repos[nome] = e
    agora = datetime.now(timezone.utc)
    paineis = [verificar_painel(p, repos, agora, cfg.get("limite_variacao", 0.4)) for p in cfg["paineis"]]
    cont = {s: sum(1 for p in paineis if p["status"] == s) for s in (VERDE, AMARELO, VERMELHO, CINZA, ACTIONS)}
    avaliados = cont[VERDE] + cont[AMARELO] + cont[VERMELHO]
    res = {"gerado_em": agora.astimezone(BRT).strftime("%d/%m/%Y %H:%M"), "contagem": cont,
           "saudaveis_pct": round(100 * cont[VERDE] / avaliados, 1) if avaliados else None,
           "paineis": paineis, "workflows_actions": cfg.get("workflows_actions", []),
           "fora_do_monitoramento": cfg.get("fora_do_monitoramento", [])}
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if a.saida == "-":
        print(txt)
    else:
        with open(a.saida, "w", encoding="utf-8") as f:
            f.write(txt)
        print(f"{a.saida}: {cont}; saudáveis {res['saudaveis_pct']}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
