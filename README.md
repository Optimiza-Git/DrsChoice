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
- Las oportunidades B2B se registran para su asignación manual por Ventas. La dirección configurada identifica el destino previsto.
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

## José 3.1.3 · Claude Sonnet 5.6

En los listados, José usa «nuestro catálogo», separa producto y marca con «·» y muestra únicamente descripciones completas. Si falta la marca, conserva el nombre de la ficha.

La versión 3.1.3 incluye la corrección del bucle de Soporte. Distingue entre una ficha que falta en la web y una solicitud de postventa. Un saludo independiente o un cierre permite iniciar una consulta nueva. Una cotización guarda los datos aportados por el usuario y conserva sus correcciones.

El clasificador, José, Cipher y Claudia comparten `modelo.llm` en `config.json`. La configuración usa `claude-sonnet-5-6` y el cliente de Messages de `claude_api.py`. Mantén `ANTHROPIC_API_KEY` en el entorno. Voyage sigue a cargo de los vectores.

### Catálogo

Cuando hay fichas de Excel para una familia, José las usa para contar, comparar y resolver modelos sin duplicarlos con los del catálogo histórico. La cantidad refleja la fuente cargada. La disponibilidad y la publicación actual en la web requieren validación comercial. Mantén el Excel original en `data/`. Si un enlace de compra está detrás de un título de Excel, el agente compara fila, producto, ficha web, título, canal y dominio antes de ofrecerlo. Si la coincidencia falla, omite el enlace.

### Pruebas previas al despliegue

Ejecutar en la raíz del repositorio con las dependencias de `requirements.txt` instaladas.

```bash
python -m unittest discover -v
python -m qa.revisar_catalogo knowledge_base.json
```

Las pruebas usan el catálogo de la rama y una base SQLite temporal. Las respuestas de Anthropic, los vectores y el envío por Twilio se simulan. Algunos controles fijan cantidades del catálogo actual para detectar cambios de fuente. Revisarlos si se actualiza el Excel.

La prueba optativa `python -m qa.probar_sonnet` realiza una consulta ficticia a Anthropic con la clave del entorno. Consume tokens. No envía WhatsApp ni crea un lead.

### Despliegue y verificación

Antes de reemplazar una instancia, respaldar `drschoice_metrics.db` si se deben conservar los registros. La base se escribe en el directorio de trabajo. Este cambio mantiene el esquema y deja los envíos por correo desactivados.

Tras el despliegue, consultar `GET /` y comprobar `version` igual a `3.1.3` y `model` igual a `claude-sonnet-5-6`. Probar «Busco una trotadora» y comprobar los estados de `claude.clasificador` y `claude.jose`. Probar «Quiero cotizar una trotadora Pluto» para verificar también `claude.claudia`. Solo ciertas entradas requieren Cipher. El estado de cada tarea corresponde al proceso actual.

- `sin_prueba` indica que la tarea aún no ha consultado al modelo.
- `ok` indica que se confirmó el modelo y el formato esperado en la última respuesta de esa tarea.
- `error` o `formato_invalido` requieren revisar los registros técnicos. La aplicación puede ofrecer respuestas locales aunque haya fallado una llamada.

Si se necesita volver al modelo anterior, cambiar `modelo.llm` a `claude-sonnet-4-6`, volver a desplegar y repetir las comprobaciones.
