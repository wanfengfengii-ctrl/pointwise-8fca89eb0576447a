import json
from html import escape

from desk.store import BadInput, name


def text(value):
    return escape(str(value), quote=True)


def data_attrs(**fields):
    return ''.join(
        f' data-{key.replace("_", "-")}="{text(value)}"'
        for key, value in fields.items()
    )


def page(title, body, message=''):
    notice = f'<p id="message" role="status">{text(message)}</p>' if message else ''
    return f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{text(title)} · 河湾灯光</title>
<style>
:root {{ color-scheme: light; font: 16px/1.5 system-ui, sans-serif; color: #202723; background: #f5f5ed; }}
body {{ margin: 0; }} main, nav {{ max-width: 70rem; margin: auto; padding: 1rem; }}
header {{ background: #153a30; }} nav {{ display: flex; flex-wrap: wrap; gap: 1rem; }}
nav a {{ color: #fff; }} a {{ color: #175b45; }} h1 {{ margin: .5rem 0 1rem; }}
section, form {{ margin-bottom: 1.3rem; }} form {{ display: grid; gap: .6rem; max-width: 51rem; }}
label {{ display: grid; gap: .2rem; }} input, textarea, button {{ font: inherit; }}
input, textarea {{ color: inherit; border: 1px solid #7b8981; padding: .4rem; border-radius: .25rem; }}
textarea {{ font-family: monospace; }} button {{ justify-self: start; padding: .35rem .85rem; }}
.table {{ overflow-x: auto; }} table {{ width: 100%; border-collapse: collapse; background: #fff; }}
caption {{ text-align: left; font-weight: bold; padding: .3rem 0; }} th, td {{ text-align: left; border-bottom: 1px solid #ddd; padding: .35rem .6rem; }}
#message {{ background: #ffebbf; border-left: 4px solid #8f5616; padding: .5rem; }}
</style></head><body><header><nav aria-label="业务入口">
<a href="/">灯光练习台</a><a href="/setup">标定</a><a href="/preview">校样</a>
<a href="/release">发行查询</a><a href="/load">领谱</a><a href="/base">普通底灯</a>
<a href="/history">复盘</a></nav></header><main><h1>{text(title)}</h1>{notice}{body}</main></body></html>'''


def form(path, form_id, controls, label, *, method='post'):
    return (
        f'<form action="{text(path)}" id="{text(form_id)}" method="{method}">'
        f'{controls}<button type="submit">{text(label)}</button></form>'
    )


def field(key, label, value=''):
    return (
        f'<label>{text(label)}<input name="{text(key)}" '
        f'value="{text(value)}" required="required" /></label>'
    )


def hidden(key, value):
    return f'<input type="hidden" name="{text(key)}" value="{text(value)}" />'


def textarea(key, label, value):
    return (
        f'<label>{text(label)}<textarea name="{text(key)}" rows="7">'
        f'{text(value)}</textarea></label>'
    )


def cells(values):
    return ''.join(f'<td>{text(value)}</td>' for value in values)


def row(values, **markers):
    return f'<tr{data_attrs(**markers)}>{cells(values)}</tr>'


def table(caption, headings, rows):
    headers = ''.join(f'<th scope="col">{text(heading)}</th>' for heading in headings)
    return (
        f'<div class="table"><table><caption>{text(caption)}</caption>'
        f'<thead><tr>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    )


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


def json_field(fields, key, label):
    raw = fields.get(key)
    if raw is None:
        raise BadInput(f'缺少{label}')
    try:
        return json.loads(raw, parse_float=str)
    except (ValueError, RecursionError) as error:
        raise BadInput(f'{label}须为有效 JSON') from error


def form_int(fields, key, label, *, minimum=0):
    raw = name(fields.get(key), label)
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 19:
        raise BadInput(f'{label}须为整数')
    value = int(raw)
    if value < minimum or value > 2**63 - 1:
        raise BadInput(f'{label}超出可用范围')
    return value
