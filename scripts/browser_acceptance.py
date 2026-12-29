import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

OUT = Path(os.environ.get('UI_ACCEPTANCE_OUT') or Path(__file__).resolve().parent.parent / 'artifacts' / 'ui-acceptance')
OUT.mkdir(parents=True, exist_ok=True)
results = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for width, height in [(1440, 1000), (390, 844)]:
        context = browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce')
        page = context.new_page()
        errors, calls = [], []
        if width == 1440:
            page.add_init_script("""(() => {
                navigator.geolocation.getCurrentPosition = (success) => {
                    window.finishLocation = () => success({coords: {latitude: 36.6, longitude: 117}});
                };
                const fetch = window.fetch;
                window.fetch = (url, options) => {
                    const request = new URL(url, location.href);
                    const query = request.searchParams.get('q');
                    // Simulate a response already being decoded when its request is superseded.
                    if (request.pathname === '/api/policies' && query === 'old-response') {
                        return Promise.resolve({
                            ok: true,
                            json: () => new Promise(resolve => {
                                window.finishOldSearch = () => resolve({policies: [{source: '旧搜索结果'}]});
                            }),
                        });
                    }
                    return fetch(url, options);
                };
            })();""")
        page.on('pageerror', lambda error: errors.append(str(error)))
        def api(route):
            url = route.request.url
            calls.append(url)
            if 'stream_query' in url:
                data = 'data: ' + json.dumps({'type': 'complete', 'result': {'answer': '测试回答：请核对官方政策来源。', 'sources': [], 'confidence': .8}}, ensure_ascii=False) + '\n\n'
                if 'invalid-stream' in url:
                    data = 'data: {invalid\n\n'
                route.fulfill(status=200, content_type='text/event-stream', body=data)
                return
            if 'health' in url:
                data = {'status': 'healthy', 'agent_ready': True, 'kb_ready': True}
            elif 'kb_stats' in url:
                data = {'documents_list': [{'source': '家电政策测试文件.pdf'}]}
            elif 'metrics' in url:
                data = {'sessions': 1, 'avg_latency_ms': 125, 'error_rate': 0}
            elif '/policies?' in url and 'new-response' in url:
                data = {'policies': [{'source': '新搜索结果'}]}
            elif 'batch_query' in url or 'sync_policies' in url or '/policies?' in url:
                route.fulfill(status=503, content_type='application/json', body='{"detail":"test unavailable"}')
                return
            else:
                data = {}
            route.fulfill(status=200, content_type='application/json', body=json.dumps(data, ensure_ascii=False))
        page.route('**/api/**', api)
        page.goto('http://127.0.0.1:5173', wait_until='networkidle')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'landing overflow'
        page.screenshot(path=str(OUT / f'landing-{width}.png'), full_page=True)
        page.get_by_role('button', name='进入系统', exact=True).click()
        expect(page.get_by_label('政策咨询问题')).to_be_visible()
        field = page.get_by_label('政策咨询问题')
        field.fill('测试政策问题')
        field.dispatch_event('keydown', {'key': 'Enter', 'isComposing': True})
        page.wait_for_timeout(150)
        assert not any('stream_query' in call for call in calls), 'IME submitted query'
        field.press('Enter')
        expect(page.get_by_text('测试回答：请核对官方政策来源。', exact=True)).to_be_visible()
        assert sum('stream_query' in call for call in calls) == 1, 'duplicate submit'
        page.screenshot(path=str(OUT / f'chat-{width}.png'), full_page=True)
        if width == 1440:
            field.fill('invalid-stream')
            field.press('Enter')
            expect(page.get_by_text('服务返回的数据格式异常，请重新发送问题。')).to_be_visible()
            field.fill('重试咨询')
            field.press('Enter')
            expect(page.get_by_text('测试回答：请核对官方政策来源。', exact=True)).to_have_count(2)
        if width < 768:
            page.get_by_label('切换导航菜单').click()
        page.get_by_role('button', name='政策公示大厅', exact=True).click()
        expect(page.get_by_text('家电政策测试文件.pdf', exact=True)).to_be_visible()
        if width == 1440:
            page.evaluate('window.finishLocation()')
            # Let callbacks and network events from this page turn flush.
            page.evaluate('() => new Promise(resolve => requestAnimationFrame(resolve))')
            assert not any('/api/geocode' in call for call in calls), 'location request after leaving chat'
            keyword = page.get_by_label('检索政策关键词')
            search = page.get_by_role('button', name='搜索', exact=True)
            keyword.fill('old-response')
            search.click()
            page.wait_for_function('typeof window.finishOldSearch === "function"')
            keyword.fill('new-response')
            search.click()
            expect(page.get_by_text('新搜索结果', exact=True)).to_be_visible()
            page.evaluate('() => { window.finishOldSearch(); return new Promise(resolve => requestAnimationFrame(resolve)); }')
            expect(page.get_by_text('新搜索结果', exact=True)).to_be_visible()
            expect(page.get_by_text('旧搜索结果', exact=True)).to_have_count(0)
        page.get_by_label('检索政策关键词').fill('家电')
        page.get_by_role('button', name='搜索', exact=True).click()
        expect(page.get_by_role('alert')).to_contain_text('搜索失败')
        page.get_by_role('button', name='刷新', exact=True).click()
        expect(page.get_by_role('alert')).to_contain_text('刷新失败')
        page.get_by_label('批量咨询问题，每行一个').fill('问题一\n问题二')
        page.get_by_role('button', name='批量咨询', exact=True).click()
        expect(page.get_by_text('批量咨询失败，请稍后重试', exact=True)).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'app overflow'
        page.screenshot(path=str(OUT / f'policies-{width}.png'), full_page=True)
        results.append({'viewport': width, 'passed': True, 'page_errors': errors, 'api_calls': len(calls)})
        assert not errors, errors
        context.close()
    browser.close()
(OUT / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(results, ensure_ascii=False))
