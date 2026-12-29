"""Build a local-only, self-contained view of the exact default rotations."""

from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template

from app_version import VERSION
from motion import ASSETS, MEDIA, PINK, POOL, ROLE, original

HERE = Path(__file__).resolve().parent


def inline(data):
    return b64encode(data).decode("ascii")


def figure(key, actor, name):
    item = MEDIA[key]
    raw = original(key).read_bytes()
    if sha256(raw).hexdigest() != item["digest"]:
        raise ValueError(f"{key} 与清单不符")
    title = escape(item["title"])
    label = f"{actor} · {name} · {title}"
    return (
        f'<button type="button" class="gif" aria-label="{label}">'
        f'<img src="data:image/gif;base64,{inline(raw)}" alt="{label}">'
        f"<b>{title}</b><small>{key}</small></button>"
    )


def build():
    tabs, groups = [], []
    for i, name in enumerate(POOL):
        tabs.append(f'<button type="button" data-tab="{i}">{name}</button>')
        groups.append(f'<template id="group{i}">')
        for role, pools in enumerate((POOL, PINK)):
            actor, keys = ROLE[role], pools[name]
            groups.append(
                f'<section><h2>{actor}<span>{len(keys)} 段</span></h2><div class="grid">'
            )
            groups.extend(figure(key, actor, name) for key in keys)
            if not keys:
                groups.append(f"<p>暂无「{name}」原片，桌宠保持静止。</p>")
            groups.append("</div></section>")
        groups.append("</template>")
    logo = inline((ASSETS / "branding" / "biduan-window-256.png").read_bytes())
    html = Template((HERE / "status_preview.html").read_text("utf-8")).substitute(
        logo=logo,
        tabs="".join(tabs),
        groups="".join(groups),
        version=VERSION,
        total=sum(len(v) for group in (POOL, PINK) for v in group.values()),
    )
    out = HERE.parent / "release" / f"彼端近况动图对照_{VERSION}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    build()
