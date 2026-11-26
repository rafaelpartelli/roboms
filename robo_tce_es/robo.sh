#!/usr/bin/env bash
# Robô do Painel TCE-ES: Gastos com a Função Saúde (partelli.pro/tce)
# extrai do Painel de Controle do TCE-ES -> monta dados.json -> confere -> envia ao site
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
HOJE=$(date +%Y-%m-%d)
mkdir -p bruto saida logs
LOG="logs/$HOJE.log"
exec >>"$LOG" 2>&1
echo "=== $(date '+%d/%m/%Y %H:%M:%S') início ==="

PY="python3"
command -v "$DIR/.venv/bin/python" >/dev/null 2>&1 && PY="$DIR/.venv/bin/python"

"$PY" extrair.py "bruto/$HOJE.json"
"$PY" montar.py "bruto/$HOJE.json" "saida/dados.json"

# trava de segurança: no mesmo período (ano/mês), não publica se a aplicação total ou o valor
# por habitante variarem mais de 40% em relação à última publicação; recusa período anterior ao
# publicado (mesmo padrão do robô InvestSUS). Regras em conferir.py.
if [ -f saida/publicado.json ]; then
  "$PY" conferir.py saida/dados.json saida/publicado.json
fi

"$PY" enviar.py saida/dados.json
cp saida/dados.json saida/publicado.json
find bruto -name '*.json' -mtime +90 -delete; find logs -name '*.log' -mtime +90 -delete
echo "=== $(date '+%d/%m/%Y %H:%M:%S') concluído ==="
