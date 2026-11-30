# Dr's Choice Chatbot — Backend

Stack: FastAPI + Anthropic Claude + Voyage AI (RAG) + Twilio WhatsApp  
Deploy: Railway (backend) + Vercel (frontend)

## Arquitectura

```
pdfs/                          ← Catálogos PDF del cliente
data/                          ← Excels tabulares de productos
urls.txt                       ← URLs de drchoice.cl a indexar
brandbook.json                 ← Datos estáticos: empresa, brandbook, servicios
knowledge_base.json            ← Generado automáticamente ⚠️ no editar a mano
build_kb.py                    ← Script que genera el KB desde PDFs + URLs
main.py                        ← Backend FastAPI con RAG
knowledge_base.py              ← Prompt builder + utilidades RAG
.github/workflows/build_kb.yml ← Auto-actualización del KB en cada push
```

## Cómo actualizar el catálogo

### Agregar PDF nuevo
1. Subir PDF a la carpeta `pdfs/`
2. Hacer push → GitHub Actions regenera `knowledge_base.json` automáticamente

### Agregar Excel tabular de productos

1. Subir el Excel a `data/`
2. Idealmente nombrarlo `Drs Choice Tabular Completa.xlsx`
3. Hacer push → GitHub Actions regenera `knowledge_base.json`

### Agregar URL nueva
1. Editar `urls.txt` y agregar la URL
2. Hacer push → regeneración automática

### Variables de entorno en Railway
- `ANTHROPIC_API_KEY`
- `VOYAGE_API_KEY`

## Arranque del servidor
Al arrancar, el servidor vectoriza el `knowledge_base.json` con Voyage AI (~15s la primera vez).
En cada mensaje de WhatsApp/web, Hermes recupera los chunks más relevantes y José responde
con ese contexto — sin volcar los 292+ productos al prompt en cada llamada.


## Política comercial de José

José funciona como primer filtro comercial inteligente: atiende la consulta inicial, clasifica al cliente, registra datos clave y deriva al canal correcto.

Reglas vigentes:

- José no entrega precios, montos ni valores referenciales al usuario.
- José no confirma stock ni disponibilidad.
- Los precios o rangos internos solo se usan para calificar presupuesto, perfil y potencial del lead.
- Si el usuario es particular y el producto tiene URL de tienda online, José puede compartir el link y recordar que puede comprarlo en tienda.
- Si el usuario es profesional, institución, clínica, hospital, centro de rehabilitación o licitación, José no deriva a tienda online: captura datos y deriva a representante.
- Las oportunidades B2B se derivan internamente a `tzordan@doctorchoice.cl` para asignación de representante.
- Postventa, garantía, reparación o soporte técnico se deriva al formulario web `Soporte`.
- Imágenes o archivos adjuntos no se procesan por ahora; José pide un link o descripción breve.

Archivos de reglas:

- `commercial_policy.json`: política comercial editable sin tocar el código.
- `routing_rules.json`: matriz de intención/tipo de cliente/canal recomendado.
- `lead_router.py`: funciones de clasificación y routing comercial.
- `eval_cases.json`: casos de prueba para validar que José no entregue precios/stock y derive correctamente.


## Ajustes comerciales — ronda de feedback 2 (2026-09-30)

- Reembolso Isapre/seguro complementario se trata como información administrativa y **no** como postventa. La respuesta aprobada está centralizada en `commercial_policy.json`.
- Postventa deriva exclusivamente al formulario oficial **Soporte** de Freshworks. No usar recepción como fallback ni prometer plazos de respuesta.
- José valida teléfono/correo antes de confirmar registro de un lead. El número de origen de WhatsApp se considera contacto válido, pero un dato explícitamente inválido debe corregirse.
- Datos corporativos oficiales (dirección, web, tienda, Instagram y LinkedIn) están en `brandbook.json`; José no debe inventar horarios ni canales ausentes.
- Tras calificar la necesidad, José puede presentar hasta **3 alternativas** relevantes cuando existan o cuando el usuario pida opciones.
- Para B2C/compra rápida, Hermes aplica un boost moderado a productos con `url_tienda_online` para favorecer links directos de compra.
- `config.json > rag.query_expansion` contiene aliases/casos de uso controlados para mejorar recuperación semántica sin editar descripciones de producto.
- El procesamiento de imágenes sigue deshabilitado; José pide link o descripción.

### Soporte oficial

La URL configurada corresponde al enlace **Soporte** publicado en `drchoice.cl` y apunta al formulario Freshworks.

## Hotfix 3.0.1 — 2026-11-30: bucle de postventa

- El routing de postventa exige evidencia en el mensaje actual, no en las respuestas de José ni en la clasificación anterior. Los saludos y cierres se resuelven sin llamadas a embeddings/LLM.
- Un saludo independiente reinicia el contexto activo, un cierre marca la sesión cerrada y un cambio explícito de tema o la expiración de `memoria.session_timeout_horas` inicia una conversación nueva. La primera interacción de un proceso nuevo también comienza una sesión nueva. Los registros históricos en SQLite se conservan. Las métricas pueden contar más conversaciones que antes, dado que ya no se agrupan indefinidamente por teléfono.
- Una consulta posterior distinta de postventa limpia el contexto activo de ese canal; no borra los turnos registrados. Las referencias de repreguntas comerciales se usan para buscar en el catálogo, no como evidencia de que exista un modelo.
- Solo se recomiendan modelos respaldados por el catálogo recuperado (regla de prompt, no verificación externa de inventario). Se bloquea el enlace de Soporte si el mensaje actual no expresa una intención de postventa. Ante un caso ambiguo se pide aclaración.
- El envío de correo sigue fuera de alcance. Este hotfix parte del paquete de la segunda ronda del 30/09/2026; si la rama desplegada contiene cambios posteriores, revisar el diff antes de reemplazar.

### Aplicación

Reemplazar `main.py`, `lead_router.py`, `eval_cases.json` y `README.md` en la rama desplegada. Agregar `test_hotfix.py` (pruebas locales, sin claves). No reemplazar otros archivos, ni regenerar el KB por este hotfix. Ejecutar `python -m unittest -v test_hotfix.py` y `python -m py_compile main.py lead_router.py`. Hacer commit/push y verificar el redeploy en Railway. `GET /` debe devolver `version: 3.0.1-routing-hotfix`. Repetir desde el mismo número las secuencias de `eval_cases.json` y verificar también soporte y reembolsos reales. Las pruebas locales simulan las llamadas externas y la persistencia; no sustituyen la prueba de extremo a extremo de WhatsApp/Railway.
