import dataclasses
import json
import re
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from unmochon_live.api import create_app
from unmochon_live.config import Settings
from unmochon_live.schemas import Response,Evidence
from unmochon_live.ui import COOKIE,Sessions

ROOT=Path(__file__).resolve().parents[1]
KEY='synthetic-ui-test-key-that-must-not-appear-in-html'
class Engine:
    def __init__(self):self.calls=0
    async def ask(self,query):
        self.calls+=1
        return Response(request_id='synthetic-test',question=query.question,route='RAG',status='EVIDENCE_FOUND',
            answer='Synthetic test answer',evidence=[Evidence(id='synthetic-clause',text='Synthetic test clause',source_kind='corpus_clause')],backend='synthetic-test',elapsed_ms=1)

@pytest.fixture
def settings():return Settings(root=ROOT,corpus_dir=ROOT/'data/corpus',source_registry=ROOT/'config/sources.json',api_key=KEY,enable_web_search=False)

def token(html):return re.search(r'name="ui-csrf" content="([^"]*)"',html).group(1)

def test_local_browser_session_does_not_disclose_key(settings):
    engine=Engine()
    with TestClient(create_app(settings,engine),client=('127.0.0.1',45000)) as c:
        home=c.get('/')
        assert home.status_code==200 and KEY not in home.text
        assert token(home.text)
        assert 'httponly' in home.headers['set-cookie'].lower()
        assert 'samesite=strict' in home.headers['set-cookie'].lower()
        assert home.headers['cache-control']=='no-store'
        assert "script-src 'self'" in home.headers['content-security-policy']
        result=c.post('/ui/query',json={'question':'test question'},headers={'x-csrf-token':token(home.text)})
        assert result.status_code==200 and engine.calls==1
        # UI session does not substitute for the API key on the versioned endpoint.
        assert c.post('/v1/query',json={'question':'test question'}).status_code==401

def test_changes_page_needs_a_session(settings,tmp_path,monkeypatch):
    from unmochon_live import history
    monkeypatch.setattr(history,'HISTORY',tmp_path/'none.json')
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        assert c.get('/ui/changes').status_code==401
        assert c.get('/changes').status_code==200 and c.get('/ui/changes').json()==[]

def test_question_by_voice(settings,monkeypatch):
    from unmochon_live import remote
    sound={'audio':'A'*2000}
    monkeypatch.setattr(remote,'hears',False)
    monkeypatch.setattr(remote,'write_down',lambda audio:{'text':'how to apply','language':'en'})
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        assert c.get('/ui/voice').json()=={'ours':False}  # no speech model: the browser listens itself
        assert c.post('/ui/voice',json=sound).status_code==401
        headers={'x-csrf-token':token(c.get('/').text)}
        assert c.post('/ui/voice',json=sound,headers=headers).json()=={'text':'how to apply','language':'en'}
        assert c.post('/ui/voice',json={'audio':'A'*1_300_001},headers=headers).status_code==422
        def away(audio):raise remote.ServerDown('no answer')
        monkeypatch.setattr(remote,'write_down',away)
        assert c.post('/ui/voice',json=sound,headers=headers).status_code==503

def test_did_you_mean(settings):
    from types import SimpleNamespace
    from unmochon_live.spelling import Speller
    engine=Engine()
    with TestClient(create_app(settings,engine),client=('127.0.0.1',45000)) as c:
        assert c.get('/ui/meant',params={'q':'pasport'}).status_code==401
        c.get('/')
        assert c.get('/ui/meant',params={'q':'pasport'}).json()=={'question':None}  # no index, no words
        engine.rag=SimpleNamespace(original=SimpleNamespace(speller=Speller({})))
        assert c.get('/ui/meant',params={'q':'how to get a pasport'}).json()=={'question':'how to get a passport'}
        assert c.get('/ui/meant',params={'q':'ami pasport kivabe korbo'}).json()=={'question':None}  # Bangla in English letters

def test_phone_picture_is_shown_on_this_computer_only(settings,tmp_path,monkeypatch):
    from unmochon_live import phone
    monkeypatch.setattr(phone,'KEY_FILE',tmp_path/'phone_key.txt')
    with TestClient(create_app(settings,Engine()),base_url='http://127.0.0.1:8000',client=('127.0.0.1',45000)) as c:
        assert c.get('/phone').status_code==404 and c.get('/ui/phone.svg').status_code==404  # no address
        monkeypatch.setattr(phone,'address','https://some-words.trycloudflare.com')
        page=c.get('/phone')
        assert page.status_code==200 and phone.address in page.text and phone.key() in page.text
        for visitor in ({'host':'some-words.trycloudflare.com'},{'x-forwarded-for':'203.0.113.9'}):
            assert c.get('/phone',headers=visitor).status_code==404 and c.get('/ui/phone.svg',headers=visitor).status_code==404
        pytest.importorskip('segno')
        assert c.get('/ui/phone.svg').headers['content-type'].startswith('image/svg')

def test_landing_search_and_app(settings):
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        landing,search=c.get('/').text,c.get('/search').text
        assert 'class="landing"' in landing and 'home-page' in search and token(landing) and token(search)
        shown=re.sub(r'<[^>]*>','',landing)+' '.join(re.findall(r'data-en="([^"]*)"',landing))
        assert '14,906' in shown and '14,906'==f'{3309+7439+4158:,}'  # clauses of the three ministries
        # the old and new rule shown there are those that the team wrote down by hand
        pairs={p['pair_id']:p for p in json.loads((Path(__file__).resolve().parents[1]/'data/benchmark/contradictions_seed.json').read_text(encoding='utf-8'))['pairs']}
        assert [pairs[i]['older_value'].split()[0]+pairs[i]['newer_value'].split()[0] for i in ('SW_001','SW_002','SW_004')]==['≤10,000≤45,000','300650','27.2261']
        assert all(x in shown for x in ('৩০০ টাকা','৬৫০ টাকা','১০,০০০ টাকা','৪৫,০০০ টাকা','২৭.২২ লাখ','৬১ লাখ'))
        app=c.get('/static/app.webmanifest').json()
        assert c.get(app['start_url']).status_code==200 and app['display']=='standalone'
        assert c.get('/sw.js').headers['content-type'].startswith('text/javascript')
        for path in [i['src'] for i in app['icons']]+['/static/offline.html']+re.findall(r'(?:src|href)="(/(?:static|logo)/[^"]+)',landing):
            assert c.get(path).status_code==200
        assert all('app.webmanifest' in page for page in (landing,search))

@pytest.mark.parametrize('headers',[{'x-forwarded-for':'5.6.7.8'},{'host':'laptop.example.ts.net'}])
def test_visitor_through_a_tunnel_needs_the_key(settings,headers):
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000),base_url='https://testserver') as c:
        assert token(c.get('/search',headers=headers).text)==''
        login=c.post('/ui/login',json={'key':KEY},headers=headers)
        cookie=login.headers['set-cookie'].lower()
        assert login.status_code==200 and 'secure' in cookie and 'max-age=2592000' in cookie

def test_accessibility_panel_is_on_every_page(settings):
    from unmochon_live.web_page import OURS
    pages=[OURS,(ROOT/'UI/static/pdfjs/web/viewer.html').read_text(encoding='utf-8'),
           (ROOT/'src/unmochon_live/ui/static/clause.html').read_text(encoding='utf-8')]
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        pages+=[c.get(path).text for path in ('/','/results','/changes')]
        assert all('/static/access.js' in page and '/static/access.css' in page for page in pages)
        assert c.get('/static/access.js').status_code==200 and c.get('/static/cursor.svg').status_code==200

@pytest.mark.parametrize('headers',[{}, {'x-csrf-token':'wrong'}])
def test_ui_csrf_required(settings,headers):
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        c.get('/')
        assert c.post('/ui/query',json={'question':'test question'},headers=headers).status_code==403

@pytest.mark.parametrize('headers',[{'origin':'https://evil.example'},{'sec-fetch-site':'cross-site'}])
def test_ui_cross_origin_rejected(settings,headers):
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        home=c.get('/');headers['x-csrf-token']=token(home.text)
        assert c.post('/ui/query',json={'question':'test question'},headers=headers).status_code==403

def test_remote_client_must_login_even_in_local_config(settings):
    with TestClient(create_app(settings,Engine()),client=('203.0.113.5',45000)) as c:
        home=c.get('/')
        assert token(home.text)=='' and COOKIE not in c.cookies
        assert c.post('/ui/query',json={'question':'test question'}).status_code==401
        assert c.post('/ui/login',json={'key':'wrong'}).status_code==401
        assert c.post('/ui/login',json={'key':'বাংলা ভুল key'}).status_code==401
        login=c.post('/ui/login',json={'key':KEY})
        assert login.status_code==200
        assert c.post('/ui/query',json={'question':'test question'},headers={'x-csrf-token':login.json()['csrf']}).status_code==200

def test_production_never_autologins_loopback(settings):
    s=dataclasses.replace(settings,app_env='production')
    with TestClient(create_app(s,Engine()),base_url='https://testserver',client=('127.0.0.1',45000)) as c:
        assert token(c.get('/').text)==''
        login=c.post('/ui/login',json={'key':KEY})
        assert 'secure' in login.headers['set-cookie'].lower()
        assert c.post('/ui/query',json={'question':'test question'},headers={'x-csrf-token':login.json()['csrf']}).status_code==200
        assert c.get('/docs').status_code==404

def test_session_forgery_and_expiry(monkeypatch):
    sessions=Sessions('synthetic-key')
    cookie,data=sessions.issue()
    assert sessions.read(cookie)['csrf']==data['csrf']
    assert sessions.read(cookie+'0') is None
    assert sessions.read('not.a.valid.cookie') is None
    monkeypatch.setattr(time,'time',lambda:data['expires']+1)
    assert sessions.read(cookie) is None

def test_results_and_assets_are_served_without_template_reflection(settings):
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        r=c.get('/results',params={'q':'<script>alert(1)</script>'})
        assert r.status_code==200 and '<script>alert(1)</script>' not in r.text
        assert '<meta charset="UTF-8">' in r.text
        for path in ['/static/style.css','/static/app.js']:
            assert c.get(path).status_code==200
        assert c.get('/static/../config.py').status_code==404
        assert c.get('/.env').status_code==404

@pytest.mark.parametrize('path',['/logo/unmochon_icon.png','/logo/unmochon_word.png','/static/fonts/NotoSansBengali.ttf'])
def test_optional_original_binary_assets(settings,path):
    local = Path(__file__).resolve().parents[1]/'src/unmochon_live/ui/static'/path.removeprefix('/static/').lstrip('/')
    if not local.is_file():
        pytest.skip('Original binary asset omitted from code-only snapshot: '+path)
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        assert c.get(path).status_code==200

def test_ui_input_limits_and_shared_result_contract(settings):
    with TestClient(create_app(settings,Engine()),client=('127.0.0.1',45000)) as c:
        headers={'x-csrf-token':token(c.get('/').text)}
        assert c.post('/ui/query',json={'question':'  '},headers=headers).status_code==422
        body={'question':'test question','top_k':3}
        ui=c.post('/ui/query',json=body,headers=headers).json()
        api=c.post('/v1/query',json=body,headers={'x-api-key':KEY}).json()
        for field in ['schema_version','route','status','backend','evidence']:
            assert ui[field]==api[field]
