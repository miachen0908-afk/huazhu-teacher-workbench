"""Platform entries verified through live phase-A research.

Collection and write-back selectors are added only after authenticated inspection.
"""
from urllib.parse import urlsplit, urlunsplit
import re

ACADEMIC_URLS = (
    'https://kingojw.scauzj.edu.cn:801/',
    'https://202.103.141.242:801/cas/login.action',
)
LEGACY_ACADEMIC_URL = 'http://202.103.141.242:801/frame/homes.action'

PLATFORMS = {
    'academic': {'name': '华南农业大学珠江学院教务系统',
                 'entry_url': ACADEMIC_URLS[0]},
    'chaoxing': {'name': '超星学习通教师端',
                'entry_url': 'https://passport2.chaoxing.com/login'},
}


class PlatformVerificationRequired(Exception):
    pass


class PlatformNetworkBlocked(Exception):
    pass


class PlatformNavigationRequired(Exception):
    pass


class PlatformExportFailed(Exception):
    pass


def clean_url(value):
    parsed = urlsplit(value)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('请填写有效的平台 HTTP 或 HTTPS 地址。')
    # Temporary parameters and credentials never enter connection settings or logs.
    path = re.sub(r';jsessionid=[^/;]*', '', parsed.path or '/', flags=re.I)
    return urlunsplit((parsed.scheme, parsed.netloc, path, '', ''))


def describe_page(page):
    """Read structure only. Never extract input values, cookies or request headers."""
    frames = []
    for frame in page.frames:
        address = frame.url
        if not address.startswith(('http://', 'https://')):
            continue
        structure = frame.evaluate("""() => ({
            forms: document.forms.length,
            tables: document.querySelectorAll('table').length,
            inputs: Array.from(document.querySelectorAll('input:not([type=hidden]), textarea, select')).slice(0,80).map(e => ({
                tag:e.tagName.toLowerCase(), type:e.type||'', name:e.name.slice(0,80), id:e.id.slice(0,80)
            })),
            buttons: Array.from(document.querySelectorAll('button,input[type=button],input[type=submit]'))
                .map(e=>(e.tagName==='INPUT'?e.value:e.textContent).trim())
                .filter(t=>/登录|登入|下载|导出|暂存|保存|提交|验证码/.test(t)).slice(0,40),
            loginRequired: Array.from(document.querySelectorAll('input[type=password]')).some(e=>e.getClientRects().length>0),
            verificationPresent: Array.from(document.querySelectorAll('input,img'))
                .some(e=>e.getClientRects().length>0 && /captcha|verifycode|randnumber|验证码/i.test(
                    [e.name,e.id,e.getAttribute('alt')||'',e.getAttribute('placeholder')||''].join(' ')))
        })""")
        frames.append({'url': clean_url(address), **structure})
    return {'url': clean_url(page.url) if page.url.startswith(('http://','https://')) else '',
            'frames': frames, 'loginRequired': any(frame['loginRequired'] for frame in frames),
            'verificationPresent': any(frame['verificationPresent'] for frame in frames)}
