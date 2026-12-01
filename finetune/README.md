# Fine-tuning QLoRA en Google Colab

Notebook: [finetune_qlora_colab.ipynb](finetune_qlora_colab.ipynb)

## Pasos

1. En Google Drive crea la carpeta `arquitectura_ft/` y copia:
   - `dataset/data/train.jsonl`
   - `dataset/data/eval.jsonl`
2. Abre el notebook en Colab (`Archivo → Subir cuaderno`).
3. `Entorno de ejecución → Cambiar tipo de entorno → GPU T4`.
4. `Entorno de ejecución → Ejecutar todo`. Acepta el permiso de Drive cuando lo pida.

Si no copias los archivos a Drive, la celda de datos te pedirá subirlos.

## Qué hace

| Paso | Detalle |
|---|---|
| Modelo base | `Qwen2.5-3B-Instruct` en 4 bits (cambiable a 1.5B o Llama-3.2-3B en la celda de configuración) |
| LoRA | r=16, alpha=16, todas las proyecciones de atención y MLP |
| Entrenamiento | 3 épocas, lr 2e-4 coseno, batch efectivo 16, pérdida solo sobre la respuesta |
| Evaluación | `eval_loss` y perplejidad antes/después + 3 preguntas de eval comparadas con la referencia |
| Salida | Adaptador LoRA + `run_info.json` en `MyDrive/arquitectura_ft/<RUN_NAME>/` |
| Opcional | `SAVE_GGUF = True` exporta GGUF `q4_k_m` para servir en CPU (llama.cpp / Ollama) en el EC2 |

Tiempo estimado en T4: ~15–25 min de entrenamiento con 806 ejemplos.

## Reentrenamiento

Para cada nueva versión del dataset (p. ej. tras sumar feedback 👍/👎), cambia `RUN_NAME`
(`qwen25-3b-arq-v2`, …) y compara `eval_loss_despues` entre los `run_info.json`.
Usa siempre el mismo `eval.jsonl` para que las versiones sean comparables.
