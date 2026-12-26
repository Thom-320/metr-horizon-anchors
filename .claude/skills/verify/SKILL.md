---
name: verify
description: Reproduce desde cero los números de este repo y los compara con los guardados en results/. Úsala antes de abrir o aprobar un PR que toque src/, scripts/, setup.sh, run.sh, requirements.lock.txt, results/ o cifras del README o del memo, y cuando pregunten si los resultados se reproducen. Para cambios solo de texto basta el paso 1.
---
# Verificar la reproducción

**Nunca cambies un resultado guardado, una cifra, una semilla ni una tolerancia para que algo coincida.** Reporta la diferencia; decide Thomas.

Los scripts sobrescriben `results/` y `AGENTS.md` prohíbe `run.sh` en el repo: trabaja en una copia desechable de `HEAD` (haz commit antes) y no traigas nada de ella. Tiempos medidos con 4 núcleos.

## 1. Instalar (12 s) y prueba rápida (3 s)
Requiere `git`, `curl`, `uv`, `shasum` y red a github.com, metr.org y PyPI; ninguna clave.
```bash
COPIA="$(mktemp -d)/copia" && git clone -q . "$COPIA" && cd "$COPIA" && echo "COPIA=$COPIA" && time ./setup.sh
```
Si la shell no conserva variables, empieza cada bloque con `COPIA=` y la ruta impresa; no repitas `mktemp`, que crearía otra copia. `runs.jsonl` debe dar `OK`. Si avisa que cambió el archivo de metr.org, dilo: la réplica usa otra referencia.
```bash
cd "${COPIA:?}" && uv pip install -q --python .venv/bin/python pytest && .venv/bin/python -m pytest -q
cd "${COPIA:?}" && bash scripts/reproduce_offline.sh
```
Esperado: `8 passed`; después, código 1 con 16 `yes`, 3 `NOT DERIVABLE` y 1 `NO` (IC «unbounded» de Opus 4.6), ya explicados en `AGENTS.md`. Cualquier otro fallo es nuevo.

## 2. Reproducir (10 min; en segundo plano)
Borra antes las salidas **de la copia**: si un script falla, su archivo viejo parecería reproducido. No bajes `MHV_NBOOT` de 1000: cambia los intervalos.
```bash
cd "${COPIA:?}" && rm results/*.csv results/*.json && touch results/_borrado && time ./run.sh
```

## 3. Comparar cada número
Tolerancia del repo: diferencia relativa 0 a 6 decimales (README, hallazgo 1), es decir, menor que 5e-7. Logs (tiempos, rutas) y figuras no se comparan. La referencia es `HEAD`: si la rama cambió `results/`, muéstralo aparte con `git diff --stat origin/main...HEAD -- results` en el repo.
```bash
cd "${COPIA:?}" && ls results/_borrado && python3 - <<'PY'
import json, pathlib, re, subprocess
sh = lambda *a: subprocess.run(a, text=True, capture_output=True, check=True).stdout
norm = lambda f, t: json.dumps(json.loads(t), sort_keys=True) if f.endswith("json") else t  # el orden de claves no cuenta
NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?!\w)")
for f in sh("git", "ls-files", "--", "results/*.csv", "results/*.json").split():
    if not pathlib.Path(f).exists():
        print("NO SE PUDO CORRER", f); continue
    old, new = norm(f, sh("git", "show", f"HEAD:{f}")), norm(f, pathlib.Path(f).read_text())
    pairs = [(a, b, abs(float(a) - float(b)) / (abs(float(a)) or 1)) for a, b in zip(NUM.findall(old), NUM.findall(new))]
    bad = [p for p in pairs if not p[2] < 5e-7]
    same_text = NUM.sub("#", old) == NUM.sub("#", new)
    print("DIFIERE" if bad or not same_text else "REPRODUCIDO", f, f"n={len(pairs)} max_rel={max((p[2] for p in pairs), default=0):.1e}", "" if same_text else "(cambió el texto o el número de celdas)")
    if len(NUM.findall(old)) != len(NUM.findall(new)): continue  # pares desalineados
    for a, b, r in bad: print(f"  guardado {a}  obtenido {b}  rel {r:.1e}")
PY
```

## 4. Informar: tabla por archivo, tiempos, máquina y un veredicto por número
- **Reproducido**: se regeneró y está dentro de la tolerancia.
- **Difiere**: se regeneró y está fuera; da valor guardado, valor obtenido y comando.
- **No se pudo correr**: no se regeneró; da comando y error. No es ni reproducido ni diferencia.
