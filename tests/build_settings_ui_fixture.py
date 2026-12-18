"""Build an offline real-DOM regression document from the current assets.

Only TESTER runs it. No network, server, secrets, or worktree mutation.
Output path must be new, absolute and outside the worktree.
"""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}


class Tree(HTMLParser):
    """Minimal markup tree for the separate Node DOM-model test."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = {"tag":"document","attrs":{},"children":[]}
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node={"tag":tag,"attrs":dict(attrs),"children":[]}
        self.stack[-1]["children"].append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i]["tag"]==tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if data.strip():
            self.stack[-1]["children"].append({"text":data})


def build_document():
    html=(ROOT/"index.html").read_text(encoding="utf-8")
    css=(ROOT/"styles.css").read_text(encoding="utf-8")
    app=(ROOT/"live.js").read_text(encoding="utf-8")+"\n"+(ROOT/"app.js").read_text(encoding="utf-8")
    fixture=(ROOT/"tests/settings_ui_fixture.js").read_text(encoding="utf-8")
    link='<link rel="stylesheet" href="styles.css">'
    script='<script src="app.js" defer></script>'
    if html.count(link)!=1 or html.count(script)!=1 or html.count("</body>")!=1:
        raise ValueError("Unexpected application asset markup")
    if "</script" in (fixture+app).lower() or "</style" in css.lower():
        raise ValueError("Unexpected inline closing tag")
    # Inline actual assets; restrict all network/storage-dependent resources.
    policy='<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; connect-src \'none\'; base-uri \'none\'; form-action \'none\'">'
    html=html.replace("<head>","<head>\n"+policy,1).replace(link,"<style>"+css+"</style>").replace(script,"").replace('<script src="live.js" defer></script>',"")
    return html.replace("</body>","<script>"+fixture+"</script>\n<script>"+app+"</script>\n<script>window.runSettingsUIRegression();</script>\n</body>")


def build_tree():
    parser=Tree()
    parser.feed((ROOT/"index.html").read_text(encoding="utf-8"))
    parser.close()
    return json.dumps(parser.root,ensure_ascii=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--format",choices=("html","dom-json"),default="html")
    args=parser.parse_args()
    output=args.output.resolve()
    if not args.output.is_absolute() or output.is_relative_to(ROOT) or output.exists():
        parser.error("Choose a new absolute output outside the worktree")
    value=build_document() if args.format=="html" else build_tree()
    with output.open("x",encoding="utf-8") as handle:
        handle.write(value)
    print("Fixture prepared:",args.format)


if __name__=="__main__":
    main()
