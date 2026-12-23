# TDG UNAL · Generación de Contenido con IA

Generación local de redacción y composiciones universitarias a partir de una solicitud guiada. El flujo combina **Qwen3-4B, recuperación BGE-M3, PixArt Sigma con adaptador y un compositor PNG/SVG**.

Entrega una imagen continua y hasta tres propuestas con tratamientos textuales distintos. Son borradores editables para revisión humana; no equivalen a aprobación institucional.

 Los adaptadores y datos propios se descargan por separado desde Google Drive; el asistente de inicio descarga y verifica el paquete automáticamente. Los modelos base se obtienen de las revisiones fijadas en Hugging Face.

## Qué permite hacer

- Escribir una idea y confirmar únicamente los datos conocidos.
- Conservar u omitir subtítulo, descripción, CTA y lema de forma independiente.
- Omitir la dependencia si no fue aportada; no completar fechas ni lugares con antecedentes históricos.
- Generar una escena integrada con PixArt y combinar atributos tipográficos según el contenido y la imagen.
- Descargar PNG, SVG con textos editables, SVG de apariencia exacta y ZIP.
- Conservar solicitudes, decisiones, configuraciones y resultados en un archivo SQLite local.

Las tres propuestas comparten redacción e imagen base. Su diversidad corresponde a la distribución y representación de los textos; no son tres inferencias visuales independientes.

![Tres propuestas obtenidas en la validación local con una solicitud sintética](examples/demo.jpg)

## Organización

```text
src/
  interface/                formulario, servidor, worker y almacenamiento
  flow/                     construcción del flujo y diversidad tipográfica
  template/
    productor/              redactor, RAG y controles actuales
    code/                   imagen, medición y planificación
    native_compositor/      render, identidad y exportación
    runner.py               ejecución secuencial de las etapas
  backend/                  lectura y escritura atómica de registros
config/                     revisiones, hashes y procedencia de fuentes
requirements/               dependencias directas y restricciones por entorno
tools/                      configurar, comprobar, ejecutar y empaquetar
examples/                   solicitud sintética
tests/                      contratos de solicitud, recursos y HTTP
docs/                       metodología, reproducción y auditoría
.github/workflows/          comprobaciones ligeras sin modelos
```

## Requisitos

Las pruebas utilizaron Python 3.11.16, Windows, CUDA 12.4, una RTX 2060 SUPER de 8 GiB y aproximadamente 32 GiB de RAM. Se mantienen dos entornos para evitar mezclar las dependencias textuales y visuales.

| Componente | Implementación de esta entrega |
|---|---|
| Interpretación, redacción y planificación | Qwen3-4B; adaptador textual original `qwen3_redactor_completo_v1` |
| Recuperación textual | BGE-M3, índice institucional y prioridad de siglas exactas |
| Imagen | PixArt Sigma XL 2 1024 MS; adaptador de captions revisados, checkpoint 1500 |
| Composición | Ancízar Sans, ejemplos de geometría y atributos, render raster/SVG |
| Persistencia e interfaz | SQLite y servidor HTTP de la biblioteca estándar |

No se incorporan folds de validación cruzada, otros generadores ni entornos de evaluación. RAGAS, TIFA, TOPIQ y BASNet no se ejecutan dentro de este flujo.

## Instalación y ejecución

### Inicio simplificado en Windows

Con Python 3.11 instalado y una GPU NVIDIA compatible, ejecutar desde la raíz:

```powershell
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
```

El asistente prepara dos entornos aislados, instala las dependencias fijadas, instala y verifica los recursos, descarga las revisiones de los modelos base y abre el formulario en **http://127.0.0.1:8766**. La primera instalación necesita Internet, espacio para los modelos y tiempo de descarga. Mantener PowerShell abierto mientras se usa la interfaz.

### Abrir la interfaz

Desde la carpeta del repositorio, ejecutar únicamente:

```powershell
& .\.venv-text\Scripts\python.exe tools/run_interface.py --open
```

Este comando inicia el servidor y abre **http://127.0.0.1:8766**, sin repetir la instalación ni las descargas. Mantener PowerShell abierto durante el uso. Para detener el servidor, pulsar **Ctrl + C**. Abrir la dirección en el navegador requiere que el servidor esté ejecutándose.

## Referencias

[Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B) · [BGE-M3](https://huggingface.co/BAAI/bge-m3) · [PixArt Sigma](https://huggingface.co/PixArt-alpha/PixArt-Sigma-XL-2-1024-MS) · [Transformers](https://github.com/huggingface/transformers) · [Diffusers](https://github.com/huggingface/diffusers) · [PEFT](https://github.com/huggingface/peft) · [LayoutPrompter](https://github.com/microsoft/LayoutGeneration/tree/main/LayoutPrompter)

