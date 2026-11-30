"""Local regression tests, no API credentials or external calls.
Run: python -m unittest -v test_hotfix.py
The endpoint/session functions are loaded from main.py's AST to avoid startup
side effects (Voyage, Twilio, real SQLite). HTTP and persistence are mocked.
"""
import ast
import asyncio
import json
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from lead_router import resolver_derivacion, es_postventa_actual, tipo_mensaje_social, cambio_explicito_tema

HERE = Path(__file__).resolve().parent
# The production policy/rules are not modified by this hotfix; test fixtures
# contain only the fields the router consumes. Test the real policy if present.
POLICY = {"postventa": {"url": "https://example.invalid/support"}, "cotizacion_b2b": {"derivar_a": "tzordan@doctorchoice.cl"}, "reembolsos": {"respuesta_aprobada": "Texto de reembolso aprobado"}}
if (HERE / 'commercial_policy.json').exists():
    POLICY = json.loads((HERE / 'commercial_policy.json').read_text(encoding='utf-8'))
RULES = {}
URL = POLICY['postventa']['url']
BAD = "Claro. Para postventa, garantía o soporte técnico, envía tu solicitud directamente en nuestro formulario Soporte: " + URL
STALE = {"tipo_cliente": "postventa", "intencion": "postventa", "canal_recomendado": "postventa", "score_final": 75}
HISTORY = [{"role": "user", "content": "Soy kinesiólogo y busco una trotadora"}, {"role": "assistant", "content": "Revisa la Mercury"}, {"role": "user", "content": "no sale en la web"}, {"role": "assistant", "content": BAD}]

class RouterTests(unittest.TestCase):
    def route(self, text, clf=None, hist=None, context=""):
        return resolver_derivacion(text, clf or STALE, HISTORY if hist is None else hist, context, POLICY, RULES, phone_origen='+56912345678')

    def test_reported_loop_even_with_stale_classifier(self):
        for text in ["no sale en la web", "no, digo q la mercury no sale en la pagina", "hola me operaron de la muñeca q me sirve", "hola", "quiero cotizar una trotadora", "otra consulta: busco una rodillera"]:
            with self.subTest(text=text):
                self.assertNotEqual(self.route(text)['canal_recomendado'], 'postventa')
        self.assertEqual(self.route('hola')['intencion'], 'saludo')
        self.assertEqual(self.route('gracias')['intencion'], 'cierre')
        self.assertEqual(self.route('hola me operaron de la muñeca q me sirve')['tipo_cliente'], 'particular')

    def test_true_support(self):
        for text in ['Mi equipo falló y necesito garantía. ¿Con quién hablo?', 'Necesito soporte técnico', 'Quiero devolver mi producto', '¿Cómo va la reparación de mi equipo? Tengo un reclamo', 'Me envías el formulario de soporte']:
            with self.subTest(text=text):
                self.assertEqual(self.route(text)['canal_recomendado'], 'postventa')
                self.assertEqual(self.route(text)['destino_derivacion'], URL)

    def test_not_support(self):
        for text in ['Necesito un soporte para muñeca', '¿Qué garantía tiene este equipo?', 'Cambio de tema, quiero una órtesis', '¿Tienen el link del producto?', '¿Tiene reembolso Isapre?', 'No quiero soporte técnico, quiero cotizar']:
            with self.subTest(text=text):
                self.assertFalse(es_postventa_actual(text))
                self.assertNotEqual(self.route(text)['canal_recomendado'], 'postventa')
        self.assertEqual(self.route('¿Tiene reembolso Isapre?')['intencion'], 'reembolso_cobertura')

    def test_b2b_b2c_and_contact(self):
        self.assertEqual(self.route('Soy kinesiólogo y quiero cotizar una trotadora')['canal_recomendado'], 'ventas_b2b')
        self.assertEqual(self.route('Busco un equipo para mi clínica')['tipo_cliente'], 'institucion')
        self.assertEqual(self.route('Soy particular, quiero una órtesis', context='URL tienda online: https://tienda.drchoice.cl/producto')['canal_recomendado'], 'tienda_online')
        result = self.route('Mi teléfono es 123456789012345 y mi correo es pruebaejemplo.cl')
        self.assertEqual(set(result['contacto_invalido']), {'email_invalido', 'telefono_invalido'})
        result = self.route('Hola', hist=[{'role':'assistant','content':'Correo oficial: prueba@example.cl'}])
        self.assertIsNone(result['datos_contacto_detectados']['email'])

class FakeHttp:
    def __init__(self, **kwargs): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *args): pass
    async def post(self, *args, **kwargs):
        # Deliberately emulate a model returning the stale support response.
        return SimpleNamespace(json=lambda: {'content':[{'text': BAD}]})

class EndpointTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 100.0
        self.ids = 0
        self.queries = []
        self.turns = []
        self.clf_calls = 0
        def new_conv(phone, nueva=False):
            self.ids += 1
            return self.ids
        async def clf(*args):
            self.clf_calls += 1
            return dict(STALE)
        async def cipher(*args): return {'amenaza':False,'score':0}
        def search(q, **kwargs):
            self.queries.append(q)
            return 'Trotadora Pluto Med'
        class Bg:
            def add_task(self, *args): pass
        self.bg = Bg()
        self.env = dict(monotonic=lambda: self.now, session_store={}, SESSION_TIMEOUT_SECONDS=3600,
                        get_or_create_conv=new_conv, re=re, json=json, ChatRequest=object, BackgroundTasks=object,
                        tipo_mensaje_social=tipo_mensaje_social, cambio_explicito_tema=cambio_explicito_tema,
                        es_postventa_actual=es_postventa_actual, resolver_derivacion=resolver_derivacion,
                        COMMERCIAL_POLICY=POLICY, COMERCIAL_CFG={}, ROUTING_RULES=RULES,
                        cipher_check=cipher, C_LLM=80, KB={'empresa':{'whatsapp':'test'}},
                        clasificar_perfil=clf, buscar=search, VENTANA=20,
                        registrar_turno=lambda *args: self.turns.append(args), claudia_async=lambda *args: None,
                        get_system_jose=lambda *args: 'test', httpx=SimpleNamespace(AsyncClient=FakeHttp),
                        ANTHROPIC_API_KEY='', MODEL='mock', MAX_TOKENS=300)
        source = ast.parse((HERE/'main.py').read_text(encoding='utf-8'))
        nodes = [n for n in source.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in {'get_session','consulta_rag_del_turno','chat_endpoint'}]
        for n in nodes: n.decorator_list = []
        exec(compile(ast.Module(body=nodes,type_ignores=[]), 'main.py', 'exec'), self.env)
        self.phone = '+56912345678'

    async def send(self, text):
        return await self.env['chat_endpoint'](SimpleNamespace(phone=self.phone,messages=[{'role':'user','content':text}]), self.bg)

    async def test_sequence_from_report(self):
        session = self.env['get_session'](self.phone)
        session['historial'] = HISTORY.copy()
        session['routing'] = {'canal_recomendado':'postventa'}
        for text in ['no, digo q la mercury no sale en la pagina','hola me operaron de la muñeca q me sirve','hola','hola']:
            result = await self.send(text)
            self.assertNotIn(URL,result['reply'])
            self.assertNotEqual(result['routing']['canal_recomendado'],'postventa')
        self.assertIn('Hola',result['reply'])
        self.assertGreater(self.clf_calls,0)

    async def test_support_then_new_query_and_closure(self):
        support = await self.send('Mi equipo falló y necesito garantía')
        self.assertIn(URL,support['reply'])
        self.assertEqual(self.clf_calls,0)
        result = await self.send('Busco una órtesis de muñeca')
        self.assertNotIn(URL,result['reply'])
        self.assertNotEqual(result['routing']['canal_recomendado'],'postventa')
        closed_id = self.env['session_store'][self.phone]['conv_id']
        await self.send('Gracias')
        self.assertTrue(self.env['session_store'][self.phone]['cerrada'])
        await self.send('Hola')
        self.assertNotEqual(closed_id,self.env['session_store'][self.phone]['conv_id'])

    async def test_timeout_and_followup_search(self):
        await self.send('Soy kinesiólogo y busco una trotadora')
        await self.send('cual me recomiendas')
        self.assertIn('trotadora',self.queries[-1])
        old = self.env['session_store'][self.phone]['conv_id']
        self.now += 3601
        await self.send('Quiero cotizar una rodillera')
        self.assertNotEqual(old,self.env['session_store'][self.phone]['conv_id'])
        self.assertNotIn('trotadora',self.queries[-1])

    async def test_reimbursement_then_new_topic(self):
        result = await self.send('¿Tiene código de reembolso Isapre?')
        self.assertEqual(result['reply'],POLICY['reembolsos']['respuesta_aprobada'])
        self.assertEqual(self.clf_calls,0)
        result = await self.send('Hola')
        self.assertIn('Hola',result['reply'])
        self.assertNotIn(URL,result['reply'])

if __name__ == '__main__': unittest.main()
