import asyncio
import dataclasses
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from unmochon_live.api import create_app
from unmochon_live.config import Settings
from unmochon_live.orchestrator import Orchestrator
from unmochon_live.rag import CorpusBackend,HttpBackend
from unmochon_live.registry import Registry
from unmochon_live.schemas import Evidence,Query,RagResult
from unmochon_live.web import OfficialFetcher,LiveRetriever,SourceError,verify_url,parse_page,Page

ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture
def settings():
    return Settings(root=ROOT,corpus_dir=ROOT/'data/corpus',source_registry=ROOT/'config/sources.json',enable_web_search=False)

class RagStub:
    def __init__(self,sufficient=True):self.called=0;self.sufficient=sufficient
    async def search(self,q,k):
        self.called+=1
        return RagResult(backend='mock_hybrid',sufficient=self.sufficient,evidence=[Evidence(
            id='test-clause',text='Synthetic test clause only.',source_kind='corpus_clause',document_id='test',page=2)])
class LiveStub:
    def __init__(self):self.called=0
    async def retrieve(self,*a,**kw):
        self.called+=1
        return [],['synthetic offline failure'],['OFFICIAL_PAGES_FETCHED:0'],'UNAVAILABLE'

def run(c):return asyncio.run(c)

@pytest.mark.parametrize('question,expected',[('বয়স্ক ভাতার বয়স কত?','RAG'),('নতুন NID করার নিয়ম কী?','LIVE_SERVICE'),('e-passport documents','LIVE_SERVICE'),('জাতীয় পরিচয়পত্র','LIVE_SERVICE'),('ড্রাইভিং লাইসেন্স','LIVE_SERVICE'),('passport and NID','CLARIFY')])
def test_routes(settings,question,expected):
    rag=RagStub();live=LiveStub();r=run(Orchestrator(settings,rag=rag,live=live).ask(Query(question=question,allow_web=True)))
    assert r.route==expected
    if expected!='RAG':assert rag.called==0

def test_explicit_freshness(settings):
    r=run(Orchestrator(settings,rag=RagStub(),live=LiveStub()).ask(Query(question='বর্তমান বয়স্ক ভাতা কত?',allow_web=True)))
    assert r.route=='LIVE_SERVICE' and r.status=='UNAVAILABLE'
    assert r.evidence[0].freshness=='not_checked'
    assert r.evidence[0].checked_at is None

def test_gap_escalates(settings):
    live=LiveStub();run(Orchestrator(settings,rag=RagStub(False),live=live).ask(Query(question='কৃষি নীতিমালা কী?',allow_web=True)))
    assert live.called==1

def test_web_needs_permission_first(settings):
    # a corpus gap or a known service asks first; nothing is fetched until the user agrees
    for question,sufficient in (('কৃষি নীতিমালা কী?',False),('নতুন NID করার নিয়ম কী?',False)):
        live=LiveStub();r=run(Orchestrator(settings,rag=RagStub(sufficient),live=live).ask(Query(question=question)))
        assert r.action=='REQUEST_WEB_PERMISSION' and live.called==0
    # a service question about an indexed ministry (e.g. NID for the widow allowance) stays in the corpus
    class MinistryRag(RagStub):
        async def search(self,q,k):
            return (await super().search(q,k)).model_copy(update={'ministry':'Social Welfare'})
    live=LiveStub();r=run(Orchestrator(settings,rag=MinistryRag(True),live=live).ask(Query(question='বিধবা ভাতার জন্য NID লাগবে?')))
    assert r.status=='EVIDENCE_FOUND' and live.called==0
    # a pure service question is not "answered" by a policy clause that merely mentions it
    live=LiveStub();r=run(Orchestrator(settings,rag=RagStub(True),live=live).ask(Query(question='নতুন NID করার নিয়ম কী?')))
    assert r.action=='REQUEST_WEB_PERMISSION' and live.called==0

@pytest.mark.parametrize('url',['https://nidw.gov.bd.evil.com/a','https://evil.com/?next=nidw.gov.bd','http://nidw.gov.bd/','https://user:secret@nidw.gov.bd/','https://nidw.gov.bd:444/','https://127.0.0.1/','https://evilgov.bd/'])
def test_domain_rejection(url):
    with pytest.raises(SourceError):verify_url(url)

def test_relevant_authority():
    assert verify_url('https://services.nidw.gov.bd/',('nidw.gov.bd',))=='services.nidw.gov.bd'
    with pytest.raises(SourceError):verify_url('https://brta.gov.bd/',('nidw.gov.bd',))

async def resolver(_):pass

def test_redirect_checked_before_following(settings):
    requested=[]
    def handle(request):
        requested.append(str(request.url))
        return httpx.Response(302,headers={'location':'https://evil.example/page'})
    fetch=OfficialFetcher(settings,httpx.MockTransport(handle),resolver)
    with pytest.raises(SourceError):run(fetch.fetch('https://nidw.gov.bd/'))
    assert len(requested)==1

def test_same_authority_redirect_and_hash(settings):
    def handle(request):
        if request.url.path=='/':return httpx.Response(302,headers={'location':'/docs'})
        return httpx.Response(200,headers={'content-type':'text/html; charset=utf-8'},text='<main><p>Synthetic NID application document requirement for test only.</p></main>')
    p=run(OfficialFetcher(settings,httpx.MockTransport(handle),resolver).fetch('https://nidw.gov.bd/',('nidw.gov.bd',)))
    assert p.url.endswith('/docs') and len(p.sha256)==64 and p.checked_at

@pytest.mark.parametrize('content_type,body',[('application/pdf',b'%PDF-test'),('text/html',b'x'*3000)])
def test_type_and_size_limits(settings,content_type,body):
    s=dataclasses.replace(settings,web_max_bytes=1024)
    fetch=OfficialFetcher(s,httpx.MockTransport(lambda _:httpx.Response(200,headers={'content-type':content_type},content=body)),resolver)
    with pytest.raises(SourceError):run(fetch.fetch('https://nidw.gov.bd/'))

def test_private_dns_rejected(settings):
    async def reject(_):raise SourceError('Non-public address rejected')
    called=[]
    fetch=OfficialFetcher(settings,httpx.MockTransport(lambda _:called.append(1)),reject)
    with pytest.raises(SourceError):run(fetch.fetch('https://nidw.gov.bd/'))
    assert not called

def test_script_and_navigation_removed():
    p=parse_page('https://nidw.gov.bd/',b'<nav>application fake navigation</nav><script>secret invented facts</script><main><p>Synthetic application documentation passage used only in tests.</p></main>')
    assert 'fake navigation' not in str(p.passages) and 'invented' not in str(p.passages)

class FakeFetcher:
    def __init__(self,passages):self.passages=passages
    async def fetch(self,url,domains):return Page(url,'test',self.passages,[],'2026-10-07T00:00:00+00:00','a'*64)

def test_live_evidence_is_source_text_not_generated(settings):
    registry=Registry(settings.source_registry)
    text='Synthetic NID application documents passage. Fixture only; not citizen guidance.'
    r=run(LiveRetriever(settings,registry,FakeFetcher([text])).retrieve('NID documents',registry.services[0]))
    assert r[3]=='EVIDENCE_FOUND' and r[0][0].text==text
    assert r[0][0].freshness=='checked_now_version_unknown'

def test_maintenance_is_not_service_evidence(settings):
    registry=Registry(settings.source_registry)
    r=run(LiveRetriever(settings,registry,FakeFetcher(['NID portal unavailable for scheduled maintenance.'])).retrieve('NID documents',registry.services[0]))
    assert r[3]=='NEEDS_VERIFICATION' and not r[0]

@pytest.mark.parametrize('body',[{'schema_version':'2.0','backend':'bad'}, {'backend':'bad','sufficient':True,'evidence':[]}])
def test_invalid_teammate_contract(settings,body):
    r=run(HttpBackend(settings,httpx.MockTransport(lambda _:httpx.Response(200,json=body))).search('test question',3))
    assert not r.sufficient and not r.evidence and r.warnings

def test_http_adapter_preserves_contract_and_key(settings):
    def handle(request):
        assert request.headers['x-api-key']=='rag-secret'
        import json
        assert json.loads(request.content)['schema_version']=='1.0'
        return httpx.Response(200,json={'schema_version':'1.0','backend':'real_hybrid','sufficient':True,'evidence':[{'id':'c','text':'Exact synthetic clause for contract test.','source_kind':'corpus_clause','page':4}]})
    r=run(HttpBackend(dataclasses.replace(settings,rag_api_key='rag-secret'),httpx.MockTransport(handle)).search('test question',3))
    assert r.sufficient and r.evidence[0].page==4 and r.backend=='real_hybrid'

def test_http_failure_no_silent_corpus_fallback(settings):
    r=run(HttpBackend(settings,httpx.MockTransport(lambda _:httpx.Response(503))).search('test question',3))
    assert r.backend=='teammate_http' and not r.evidence

@pytest.fixture(scope='module')
def actual_corpus():
    if not list((ROOT/'data/corpus').glob('*.jsonl')):
        pytest.skip('Original corpus JSONL omitted from code-only snapshot')
    return CorpusBackend(ROOT/'data/corpus')

def test_actual_corpus_clauses_not_mock(actual_corpus):
    r=run(actual_corpus.search('বয়স্ক ভাতার বয়স কত?',3))
    assert r.sufficient and r.backend=='corpus_bm25_baseline'
    assert r.evidence[0].page and r.evidence[0].document_id
    assert r.evidence[0].source_url and r.evidence[0].source_url.startswith('https://dss.gov.bd/')
    assert any('৬৫' in e.text and '৬২' in e.text for e in r.evidence)
    assert all(e.freshness=='not_checked' for e in r.evidence)

def test_corpus_unknown_query(actual_corpus):
    r=run(actual_corpus.search('zzqxnonexistentquasar',3))
    assert not r.sufficient and not r.evidence

def test_api_auth_validation_and_health(settings):
    s=dataclasses.replace(settings,api_key='test-key')
    app=create_app(s,Orchestrator(s,rag=RagStub(),live=LiveStub()))
    with TestClient(app) as client:
        assert client.get('/health/live').status_code==200
        assert client.get('/health/ready').json()['upstream_verified'] is False
        assert client.post('/v1/query',json={'question':'test question'}).status_code==401
        assert client.post('/v1/query',json={'question':'   '},headers={'x-api-key':'test-key'}).status_code==422
        r=client.post('/v1/query',json={'question':'বয়স্ক ভাতার বয়স কত?'},headers={'x-api-key':'test-key'})
        assert r.status_code==200 and r.json()['route']=='RAG'
        assert r.json()['request_id'] and r.json()['elapsed_ms']>=0

def test_production_requires_key(monkeypatch,tmp_path):
    monkeypatch.setenv('UNMOCHON_HOME',str(tmp_path));monkeypatch.setenv('APP_ENV','production');monkeypatch.setenv('API_KEY','')
    with pytest.raises(ValueError,match='Production requires'):Settings.load()

def test_relative_paths_do_not_depend_on_cwd(monkeypatch,tmp_path):
    monkeypatch.setenv('UNMOCHON_HOME',str(ROOT));monkeypatch.chdir(tmp_path);monkeypatch.setenv('APP_ENV','local')
    s=Settings.load();assert s.corpus_dir==ROOT/'data/corpus'

def test_fee_query_does_not_promote_document_requirements(settings):
    registry=Registry(settings.source_registry)
    text='Synthetic passport application documents requirement for test only.'
    r=run(LiveRetriever(settings,registry,FakeFetcher([text])).retrieve('passport fee',registry.services[1]))
    assert r[3]=='NEEDS_VERIFICATION'

def test_http_response_size_budget(settings):
    backend=HttpBackend(settings,httpx.MockTransport(lambda _:httpx.Response(200,content=b'x'*1000001)))
    result=run(backend.search('test question',3))
    assert not result.sufficient and not result.evidence


def test_banglish_detection():
    from unmochon_live.text import is_banglish
    assert is_banglish('NID card er pic kivabe change korbo?')
    assert is_banglish('Amar jomi register kina.')
    assert not is_banglish('How to apply for emergency food relief?')
    assert not is_banglish('বিধবা ভাতার বয়স কত')


def test_ocr_garbage_detection():
    from unmochon_live.original import looks_garbled
    E = lambda t, m=None: Evidence(id='x', text=t, source_kind='corpus_clause', metadata=m or {})
    assert looks_garbled(E("Tee ভাতার বিধৰা ছাতার hal Ea Cn a জজ ঢাকা রাজবাড়ী argent ee নদ কত শিপ উহ i Te রা a NH"))
    assert looks_garbled(E("ভালো লেখা " * 10, {"needs_review": True}))
    assert not looks_garbled(E("প্রতিবন্ধী ভাতার ক্ষেত্রে অবশ্যই সুবর্ণ নাগরিক কার্ড থাকতে হবে এবং Disability Information System (DIS) এর সাথে যাচাই করতে হবে।"))
    assert not looks_garbled(E("For the purpose of rapid food supply and managing multipurpose shelters during a disaster it is essential to store"))


def test_parse_page_drops_menus_and_link_lists():
    html = ('<html><head><title>T</title></head><body><div class="main-menu"><ul><li><a href="/a">ফরম ও ফি</a> '
            '<a href="/b">ফরম পাসপোর্টের তথ্য সংশোধনী অঙ্গীকারনামা</a></li></ul></div><div id="content"><ul><li>'
            '<a href="/x">অফিসসমূহ রাজশাহী বিভাগ বিভাগীয় পাসপোর্ট ও ভিসা অফিস</a> <a href="/y">আঞ্চলিক পাসপোর্ট অফিস</a></li></ul>'
            '<p>Synthetic paragraph: the application form and the fee are described on this page.</p></div></body></html>')
    assert parse_page('https://dip.gov.bd/', html.encode()).passages == [
        'Synthetic paragraph: the application form and the fee are described on this page.']


def test_fee_word_does_not_match_inside_office():
    from unmochon_live.web import has_word
    assert has_word('আবেদন ফি ২০ টাকা', 'ফি') and not has_word('অফিস আদেশ নং ১৭৬৩', 'ফি')


def test_fee_word_ignores_invisible_joiners():
    from unmochon_live.web import has_word
    assert not has_word('অ‌ফি‌সিয়াল পাস‌পোর্ট ইস্যুকরণ', 'ফি')


def test_banglish_detection_inflected_words():
    from unmochon_live.text import is_banglish
    assert is_banglish('haor onchol koyta jela')
    assert is_banglish('aush prodona te koto bigha jomir shohayota')
    assert not is_banglish('Is there a free seed program for farmers this season?')


def test_reranker_union_title_numbers_and_threshold():
    import types
    from unmochon_live import rerank
    assert rerank.numbers('২০টি জেলায় ৫০০ টাকা') == '20টি জেলায় 500 টাকা'
    assert rerank.doc_title('SW_LOAN_2005_00_Policy_v1').startswith('প্রতিবন্ধী')  # from doc_metadata
    assert rerank.doc_title('XX_TEST_2009_00_Policy_v1') == 'XX TEST 2009'

    class Col:
        def get(self, ids, include):
            return {'ids': ids, 'documents': [f'text {i}' for i in ids], 'metadatas': [{'doc_id': 'D'} for _ in ids]}

    class Ret:
        collection = Col()
        def search(self, q, top_k):
            return [{'id': 'a', 'text': 'alpha', 'doc_id': 'D'}, {'id': 'b', 'text': '২০ টাকা', 'doc_id': 'D'}]
        def _dense(self, q, k):
            return ['b', 'c']

    seen = []
    class Cross:
        def predict(self, pairs, batch_size=32):
            seen.extend(pairs)
            return [2.0 if '20' in c else 0.1 for _, c in pairs]

    r = rerank.Reranker.__new__(rerank.Reranker)
    r.cfg, r.cross = {'pool': 'union', 'title': True, 'numbers': True, 'threshold': 1.0}, Cross()
    top, confident = r.rank(Ret(), 'কত টাকা ২০', 3)
    assert [c['id'] for c in top] == ['b', 'a', 'c'] and confident
    assert top[2].get('dense_only') and all(c.startswith('D: ') for _, c in seen)
    r.cfg['threshold'] = 5.0
    assert r.rank(Ret(), 'x', 3)[1] is False


def test_parse_page_keeps_fee_table_rows_under_their_heading():
    html = ('<main><h2>Synthetic fee list</h2><table><tr><th>Type</th><th>Fee</th></tr><tr><td>Normal</td><td>11 Tk</td></tr>'
            '<tr><td>Urgent</td><td>22 Tk</td></tr></table><h2>Another topic</h2><p>Synthetic text about something else.</p></main>')
    assert parse_page('https://land.gov.bd/', html.encode()).passages == [
        'Synthetic fee list\nType | Fee\nNormal | 11 Tk\nUrgent | 22 Tk', 'Another topic\nSynthetic text about something else.']


def test_reranker_rejects_official_text_that_does_not_answer(settings):
    import types
    registry = Registry(settings.source_registry)
    passages = ['Synthetic passport application warning notice.', 'Synthetic passport application fee is 11 Tk.']
    class Cross:
        def predict(self, pairs, batch_size):
            return [0.9 if '11 Tk' in text else 0.2 for _, text in pairs]
    rr = types.SimpleNamespace(cross=Cross(), cfg={'threshold': 0.7676})
    ask = lambda texts: run(LiveRetriever(settings, registry, FakeFetcher(texts), reranker=rr).retrieve(
        'passport application', registry.services[1]))
    evidence, _, _, status = ask(passages)
    assert status == 'EVIDENCE_FOUND' and [e.text for e in evidence] == passages[1:]
    evidence, _, _, status = ask(passages[:1])  # shown as the closest text, not as the answer
    assert status == 'NEEDS_VERIFICATION' and [e.text for e in evidence] == passages[:1]
    Cross.predict = lambda self, pairs, batch_size: [0.01 for _ in pairs]  # unrelated: nothing is shown
    evidence, _, _, status = ask(passages[:1])
    assert status == 'NEEDS_VERIFICATION' and evidence == []


def test_saved_copy_is_used_and_marked_when_the_site_is_down(settings, tmp_path):
    async def resolver(host): pass
    up = httpx.MockTransport(lambda _: httpx.Response(200, headers={'content-type': 'text/html'},
        text='<main><p>Synthetic passport application documents passage for tests.</p></main>'))
    down = httpx.MockTransport(lambda _: httpx.Response(503))
    registry = Registry(settings.source_registry)
    ask = lambda t: run(LiveRetriever(settings, registry, OfficialFetcher(settings, t, resolver, tmp_path)).retrieve(
        'passport documents', registry.services[1]))
    assert ask(down)[3] == 'UNAVAILABLE'
    assert ask(up)[0][0].freshness == 'checked_now_version_unknown'
    evidence, warnings, _, status = ask(down)
    assert status == 'EVIDENCE_FOUND' and evidence[0].freshness == 'not_checked'
    assert any('copy saved on' in w for w in warnings)


@pytest.mark.parametrize('question,service', [('নামজারি করতে কত টাকা লাগে?', 'land'), ('পর্চা কীভাবে তুলব?', 'land'),
    ('দ্বৈত নাগরিকত্বের আবেদন কীভাবে করব?', 'home_ministry'), ('ফায়ার লাইসেন্স কীভাবে পাব?', 'fire_service')])
def test_home_and_land_questions_find_one_service(settings, question, service):
    assert [s.id for s in Registry(settings.source_registry).match(question)] == [service]


def test_parse_page_keeps_faq_answers_in_plain_divs():
    html = ('<main><div class="q"><h3>Synthetic question one?</h3><div><div>Synthetic answer one, with details.</div></div></div>'
            '<h3><div>Synthetic question two?</div></h3><div>Synthetic answer two.</div>'
            '<h3>Synthetic question three, answer loads on click?</h3><div hidden></div></main>')
    assert parse_page('https://land.gov.bd/faq', html.encode()).passages == [
        'Synthetic question one?\nSynthetic answer one, with details.', 'Synthetic question two?\nSynthetic answer two.']


def test_predict_returns_scores_in_the_given_order():
    from unmochon_live.rerank import predict
    class Cross:
        def predict(self, pairs, batch_size):
            return [len(text) for _, text in pairs]
    assert predict(Cross(), [('q', 'a'), ('q', 'abc'), ('q', 'ab')]) == [1.0, 3.0, 2.0]


def test_home_or_land_question_skips_the_document_search(settings):
    import types
    rag = RagStub()
    rag.original = types.SimpleNamespace(translator=types.SimpleNamespace(is_english=lambda q: False), reranker=None,
                                         _infer_ministry=lambda q: 'Social Welfare' if 'ভাতা' in q else None)
    ask = lambda q: run(Orchestrator(settings, rag=rag, live=LiveStub()).ask(Query(question=q)))
    assert ask('নামজারি আবেদনের ফি কত?').action == 'REQUEST_WEB_PERMISSION' and rag.called == 0
    ask('বিধবা ভাতার জন্য NID লাগবে?')
    assert rag.called == 1


def test_fresh_saved_copy_is_used_without_visiting_the_site(settings, tmp_path):
    from unmochon_live.schemas import now
    def handler(_): raise AssertionError('site visited')
    f = OfficialFetcher(settings, httpx.MockTransport(handler), resolver, tmp_path)
    registry = Registry(settings.source_registry)
    for url in registry.services[1].seeds:
        f.save(url, Page(url, 'T', ['Synthetic passport application documents passage.'], [], now(), 'a' * 64, html='<p>x</p>'))
    evidence = run(LiveRetriever(settings, registry, f).retrieve('passport documents', registry.services[1]))[0]
    assert evidence and evidence[0].freshness == 'not_checked'


def test_policy_question_that_names_other_services_searches_the_documents(settings):
    from unmochon_live.text import freshness_requested
    registry = Registry(settings.source_registry)
    assert [s.id for s in registry.match('ভিজিডি কার্ড থাকলে কি বয়স্ক ভাতা পাব?')] == []  # not the police "জিডি"
    assert [s.id for s in registry.match('থানায় জিডি করব কীভাবে?')] == ['police']
    rag = RagStub()
    ask = lambda q: run(Orchestrator(settings, rag=rag, live=LiveStub()).ask(Query(question=q)))
    ask('বয়স্ক ভাতার জন্য জন্ম নিবন্ধন আর জাতীয় পরিচয়পত্র দুটোই লাগবে?')
    ask('ফ্যামিলি কার্ড নিতে ভোটার আইডি কার্ড লাগবে?')
    assert rag.called == 2
    assert ask('জন্ম নিবন্ধন আর পাসপোর্ট কীভাবে করব?').status == 'CLARIFICATION_REQUIRED' and rag.called == 2
    assert not freshness_requested('এখন ফ্যামিলি কার্ড নিলে কি ভাতা থাকবে?')


def test_hard_test_verdicts():
    import importlib.util
    import types
    from pathlib import Path
    path = Path(__file__).parents[1] / 'benchmarks/dataset300/hard_test.py'
    spec = importlib.util.spec_from_file_location('hard_test', path)
    hard = importlib.util.module_from_spec(spec); spec.loader.exec_module(hard)
    def res(ids, status='EVIDENCE_FOUND', **k):
        return types.SimpleNamespace(evidence=[types.SimpleNamespace(id=i, document_id=i[0]) for i in ids],
                                     status=status, action=k.get('action'), service=k.get('service'))
    gold = {'gold_clauses': ['a1']}
    assert [hard.judge(gold, res(x)) for x in (['a1', 'b1'], ['b1', 'a1'], ['b1'])] == ['FIRST', 'TOP5', 'CHECK']
    assert hard.judge(gold, res(['a1'], 'NEEDS_VERIFICATION')) == 'UNSURE FIRST'
    assert hard.judge(gold, res(['b1'], 'NEEDS_VERIFICATION')) == 'NOT ANSWERED'
    assert hard.judge({}, res(['a1'])) == 'WRONG' and hard.judge({}, res([], 'NEEDS_VERIFICATION')) == 'OK'
    assert hard.judge({'gold_docs': ['a', 'b']}, res(['a1', 'a2'])) == 'ONE VERSION'
    assert hard.judge({'service': 'land'}, res([], action='REQUEST_WEB_PERMISSION', service='land')) == 'OK'


def test_speller_repairs_banglish_and_spelling():
    from unmochon_live.spelling import Speller
    s = Speller({'বিধবা': 90, 'ভাতা': 300, 'সর্বোচ্চ': 80, 'রোগী': 60, 'নিবন্ধন': 70, 'নীতি': 200, 'জামানতের': 9,
                 'ফ্যামিলি': 20, 'কার্ড': 50})
    assert s.banglish('bidhoba vata pete ki lagbe') == 'বিধবা ভাতা পেতে কি লাগবে'
    assert s.banglish('family card nile TCB card') == 'ফ্যামিলি কার্ড নিলে টিসিবি কার্ড'
    assert s.bangla('রুগি সরবচ্চ নিবন্দন') == 'রোগী সর্বোচ্চ নিবন্ধন'
    assert s.bangla('নীতিতে বিধবা ভাতা') == 'নীতিতে বিধবা ভাতা'  # correct words stay


def test_did_you_mean_asks_only_about_unknown_words():
    from unmochon_live.spelling import Speller
    s = Speller({'অগ্রাধিকার': 90, 'প্রতিবন্ধী': 300, 'ভাতা': 300, 'প্রণোদনা': 60, 'রেয়ারশব্দ': 1})
    assert s.suggest('প্রতিবন্ধী ভাতায় কারা অপরাধীকার পায়?') == 'প্রতিবন্ধী ভাতায় কারা অগ্রাধিকার পায়?'  # as the speech model wrote it
    assert s.suggest('শিতের কম্বল কি ফ্রি') == 'শীতের কম্বল কি ফ্রি'
    assert s.suggest('disabilty allowence aply') == 'disability allowance apply'
    for right in ('প্রতিবন্ধী ভাতায় কারা অগ্রাধিকার পায়?', 'প্রণোদনায় বোরো ধানের বীজ কত কেজি', 'jute seed for the haor in 2024', 'GD', 'NID 2024'):
        assert s.suggest(right) is None


def test_unsure_search_is_tried_again_and_the_surer_result_kept(monkeypatch):
    import types
    from UI import app as original
    scores = {'রুগি': 0.2, 'রোগী': 0.9, 'ভুল': 0.3, 'ঠিক': 0.1}
    asked = []

    def search(q, intents, k):
        asked.append(q)
        return [{'id': q, 'text': q, 'doc_id': 'd', 'ministry': '', 'score': scores[q],
                 'confidence_tier': 'high' if scores[q] > 0.7 else 'low'}]
    monkeypatch.setattr(original, 'reranked_search', search)
    monkeypatch.setattr(original, 'reranker', object())
    monkeypatch.setattr(original, 'build_plain_explanation', lambda *_: None)
    monkeypatch.setattr(original, 'translator', types.SimpleNamespace(to_bengali=lambda q: q))
    monkeypatch.setattr(original, 'speller', types.SimpleNamespace(bangla={'রুগি': 'রোগী', 'ভুল': 'ঠিক'}.get))
    monkeypatch.setattr(original, 'retriever', types.SimpleNamespace(collection=types.SimpleNamespace(
        get=lambda **k: {'metadatas': [{}]})))
    assert original.search_question('রুগি')['results'][0]['clause_id'] == 'রোগী'
    assert original.search_question('ভুল')['results'][0]['clause_id'] == 'ভুল'
    asked.clear()
    original.search_question('রোগী')
    assert asked == ['রোগী']  # a sure result is not searched twice


def test_old_font_text_is_not_an_answer():
    from unmochon_live.rerank import old_font
    assert old_font('Kv‡Ri bvg | GKK | j¶¨gvÎv | wWwcwc/wcwcGbwe')
    assert not old_font('বীজ ডিলার নিবন্ধন (Seed Dealer) ৫×১০ টাকা, ২০২০ সালের বিধিমালা')


def test_startup_turns_the_repair_on_with_the_real_index_format(monkeypatch, tmp_path):
    import types
    from rank_bm25 import BM25Okapi
    from scripts.retrieval import search
    from UI import app as original
    from unmochon_live import rerank
    clauses = [['বিধবা', 'ভাতা', 'নিবন্ধন', f'ধারা{i}'] for i in range(5)] + [['কৃষি', f'বিষয়{i}'] for i in range(20)]
    (tmp_path / 'bm25.pkl').write_bytes(__import__('pickle').dumps({'bm25': BM25Okapi(clauses), 'ids': list(range(25))}))
    monkeypatch.setattr(search.config, 'BM25_INDEX_PATH', str(tmp_path / 'bm25.pkl'))
    monkeypatch.setattr(search.chromadb, 'PersistentClient', lambda path: types.SimpleNamespace(
        get_collection=lambda name: types.SimpleNamespace(count=lambda: 25)))
    monkeypatch.setattr(rerank.Reranker, 'from_config', classmethod(lambda cls: None))
    for name in ('retriever', 'translator', 'reranker', 'speller', 'DOC_METADATA'):
        monkeypatch.setattr(original, name, getattr(original, name))
    original.initialize(search.HybridRetriever(model=object()), object())
    assert original.speller.counts['বিধবা'] == 5
    assert original.speller.banglish('bidhoba vata') == 'বিধবা ভাতা'
    assert original.speller.bangla('নিবন্দন') == 'নিবন্ধন'


def test_colab_launcher_answers_behind_another_address():
    import re
    import types
    from fastapi.testclient import TestClient
    from colab.open_app import for_colab
    from unmochon_live.api import create_app
    from unmochon_live.config import Settings
    from unmochon_live.schemas import Response

    async def ask(query):
        return Response(request_id="1", route="RAG", question=query.question, status="NEEDS_VERIFICATION",
                        answer=query.question, backend="x", elapsed_ms=1)
    app = create_app(Settings.load(), types.SimpleNamespace(ask=ask))
    away = {'host': '8000-abc.colab.googleusercontent.com', 'origin': 'https://8000-abc.colab.googleusercontent.com',
            'sec-fetch-site': 'cross-site'}
    with TestClient(app, client=('127.0.0.1', 5000)) as browser:  # without the launcher a public address gets no session
        assert 'name="ui-csrf" content=""' in browser.get('/', headers=away).text
    with TestClient(for_colab(app), client=('127.0.0.1', 5000)) as browser:
        token = re.search(r'csrf[^>]*content="([^"]+)"', browser.get('/', headers=away).text).group(1)
        browser.cookies.clear()
        send = lambda t: browser.post('/ui/query', headers={**away, 'x-csrf-token': t}, json={'question': 'ভাতা কত'})
        assert send(token).status_code == 200
        assert send('wrong').status_code == 403


def test_serve_uses_the_search_system_of_run_unmochon(monkeypatch):
    import uvicorn
    from unmochon_live import api, cli
    used = []
    monkeypatch.setattr(api, 'create_app', lambda settings: used.append(settings.rag_backend))
    monkeypatch.setattr(uvicorn, 'run', lambda *a, **k: None)
    monkeypatch.setattr('sys.argv', ['unmochon_live', 'serve'])
    monkeypatch.setenv('RAG_BACKEND', 'stage6')  # an old .env
    for choice in ('original', 'stage6'):
        monkeypatch.setenv('UNMOCHON_BACKEND', choice)
        cli.main()
    assert used == ['original', 'stage6']


def test_clause_index_is_opened_once_for_simultaneous_requests(monkeypatch, tmp_path):
    import time
    import types
    import chromadb
    from concurrent.futures import ThreadPoolExecutor
    from unmochon_live.clause_assist import ClauseStore
    opened = []

    def client(path):
        opened.append(path)
        time.sleep(0.05)
        return types.SimpleNamespace(get_collection=lambda name: name)
    monkeypatch.setattr(chromadb, 'PersistentClient', client)
    store = ClauseStore(str(tmp_path))
    with ThreadPoolExecutor(5) as pool:
        assert set(pool.map(lambda _: store._collection(), range(5))) == {'unmochon_clauses'}
    assert len(opened) == 1


def test_page_never_shows_a_file_name():
    import json, re
    from pathlib import Path
    from unmochon_live.titles import shown_title
    root = Path(__file__).resolve().parents[1]
    meta = json.loads((root / 'data' / 'doc_metadata.json').read_text(encoding='utf-8'))
    nodes = json.loads((root / 'data' / 'govkg' / 'govkg.json').read_text(encoding='utf-8'))['nodes']
    code = re.compile(r'_|\.pdf|00:00:00|-{2,}|\bv\d+$|^[\d\-() .]+$|^DM\b', re.I)
    ids = {n['doc_id'] for n in nodes if n['node_type'] == 'document'} | set(meta)
    shown = {i: shown_title(i, meta.get(i, {}).get('display_name') or i) for i in ids}
    assert len(ids) > 500 and not {i: t for i, t in shown.items() if code.search(t) or len(t) < 6}
    assert shown_title('SocialMin_OldAgeAll_2013_00_Policy_v1.pdf').startswith('বয়স্কভাতা')
    assert shown_title('New_doc', 'পল্লী সমাজসেবা (Policy, 2011-12-01 00:00:00)') == 'পল্লী সমাজসেবা'


def test_other_name_of_a_service_and_pages_inside_a_form():
    from unmochon_live.web import wordings
    assert wordings('নামজারির ফি কত?') == ['নামজারির ফি কত?', 'মিউটেশনের ফি কত?']
    assert wordings('ভিজিডি কার্ড কে পায়?') == ['ভিজিডি কার্ড কে পায়?']  # not "জিডি"
    rules = 'Synthetic police clearance condition for tests. ' * 5
    page = f'<body class="apex-side-nav"><form><ul class="menu"><li>Home</li></ul><p>{rules}</p></form></body>'
    assert parse_page('https://pcc.police.gov.bd/', page.encode()).passages == [rules.strip()]
    assert parse_page('https://x.gov.bd/', b'<form><p>Search here</p></form><p>Synthetic text outside of the form.</p>'
                      ).passages == ['Synthetic text outside of the form.']
