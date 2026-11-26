#!/usr/bin/env python3
"""Trava de segurança do Painel TCE-ES: compara o dados.json novo com o último publicado.

Uso: python3 conferir.py dados.json publicado.json
Sai com código 1 (publicação suspensa) quando:
  - o período novo (ano/mês de referência) é ANTERIOR ao publicado (regressão de dado);
  - no MESMO período, a aplicação total ou o valor por habitante variam mais de 40%
    (fora da faixa 0,6 a 1,5, mesmo padrão do robô InvestSUS).
Quando o período muda (mês novo ou virada do ano), os valores acumulados mudam de
patamar de forma legítima (ex.: janeiro x dezembro), então a trava de 40% não se aplica;
a validação de mínimos do montar.py continua valendo.
Arquivo publicado ausente, vazio ou ilegível: nada a comparar (primeira publicação).
"""
import json, sys


def carregar(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def periodo(d):
    m = d.get("meta") or {}
    ano, mes = m.get("anoRef"), m.get("mesMax")
    return (int(ano), int(mes)) if ano and mes else None


def blocos(a):
    """Bloco e chaves do publicado. Aceita o schema atual ("es") e o antigo ("total")."""
    if a.get("es"):
        return a["es"], "aplicacao", "valorHab"
    if a.get("total"):
        return a["total"], "aplicado", "valorMedioHabitante"
    return None, None, None


def conferir(n, a):
    bloco, k_apl, k_hab = blocos(a)
    if not bloco:
        print("sem publicação anterior legível: nada a comparar")
        return
    pn, pa = periodo(n), periodo(a)
    if pn and pa:
        if pn < pa:
            raise SystemExit(f"período novo {pn[1]:02d}/{pn[0]} é anterior ao publicado {pa[1]:02d}/{pa[0]}; publicação suspensa")
        if pn != pa:
            print(f"período mudou: {pa[1]:02d}/{pa[0]} -> {pn[1]:02d}/{pn[0]}; trava de 40% não se aplica a valores acumulados de períodos diferentes")
            return
    for chave_nova, chave_antiga, rotulo in [("aplicacao", k_apl, "aplicação total"), ("valorHab", k_hab, "valor médio por habitante")]:
        vn, va = n["es"].get(chave_nova), bloco.get(chave_antiga)
        print(f"{rotulo}: {va} -> {vn}")
        if va and (not vn or not 0.6 < vn / va < 1.5):
            raise SystemExit(f"variação suspeita em {rotulo}: {va} -> {vn}; publicação suspensa")


if __name__ == "__main__":
    conferir(carregar(sys.argv[1]), carregar(sys.argv[2]))
