# Qué es este trabajo

**Pregunta.** ¿Cuánto dependen los «horizontes temporales» de METR (TH1.1) de tiempos humanos estimados por investigadores, en vez de medidos?

**Qué afirma** (piloto exploratorio, 8 oct 2026)
- Con el código y los datos públicos de METR, el p50 de los 20 modelos coincide a 6 decimales y la duplicación desde 2023 es de 128,7 días.
- De las 31 tareas de 8 h o más, 5 tienen tiempo medido y 26 estimado.
- Solo con tareas medidas, el p50 de Claude Opus 4.6 pasa de 12,0 h a 48,6 h, más allá de la tarea medida más larga (18,5 h): su nivel no queda identificado.
- Si los tiempos estimados se multiplican por un mismo k entre 0,5 y 2, ese p50 cambia hasta un 55 % y la duplicación hasta un 6,2 %.

**Qué no afirma**
- Que las estimaciones de METR estén mal: quitar tareas estimadas también cambia el tipo de tarea.
- Que la robustez de la duplicación sea un hallazgo nuevo; METR ya lo había dicho.
- Nada confirmatorio, ni sobre modelos ausentes del archivo público. METR no lo revisó.

**Qué falta** (memo §8): prerregistro en OSF y, después, error por tarea, influencia por familia y trampas no detectadas.

## Preguntas para Thomas

1. **¿Para quién es?** El repo no lo dice. Propongo: quien use los horizontes de METR para fechar umbrales de capacidad, y METR.
2. **¿Qué lo da por terminado?** El repo no fija un final. Propongo: la nota publicada y cada cifra reproducible desde un clon limpio; lo confirmatorio, aparte.
3. **¿«La pendiente no es frágil» es demasiado fuerte?** Solo con tareas medidas, el cociente de la duplicación es 0,88 con IC [0,50; 1,15]: no detecta un cambio, pero tampoco lo descarta. Propongo limitar la frase al rango de k.
