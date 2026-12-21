"""Extract rendered answers from a locally saved WeCom journal HTML file."""
import argparse
import json
from html.parser import HTMLParser
from pathlib import Path

VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class JournalHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.answers = []
        self.group_dates = []
        self.question = None
        self.title_parts = None
        self.answer_parts = None
        self.date_parts = None
        self.capture_depth = None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set(attrs.get("class", "").split())
        if tag in ("script", "style", "svg"):
            self.skip += 1
        if self.skip:
            if tag not in VOID:
                self.stack.append((tag, set()))
            return
        ancestors = set().union(*(c for _, c in self.stack)) if self.stack else set()
        if "question-title" in classes:
            self.title_parts = []
            self.capture_depth = len(self.stack)
        elif "maileditor-editorview" in classes and "question-content" in ancestors:
            self.answer_parts = []
            self.capture_depth = len(self.stack)
        elif any(c.startswith("StatGroupHeader_dateRow__") for c in classes):
            self.date_parts = []
            self.capture_depth = len(self.stack)
        if self.answer_parts is not None and tag in ("br", "p", "div", "li"):
            self.answer_parts.append("\n")
        if tag not in VOID:
            self.stack.append((tag, classes))

    def handle_endtag(self, tag):
        if self.skip:
            if tag in ("script", "style", "svg"):
                self.skip -= 1
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == tag:
                    del self.stack[i:]
                    break
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if self.capture_depth is not None and len(self.stack) <= self.capture_depth:
            if self.title_parts is not None:
                self.question = "".join(self.title_parts).strip()
                self.title_parts = None
            elif self.answer_parts is not None:
                text = "\n".join(s.strip() for s in "".join(self.answer_parts).splitlines() if s.strip())
                self.answers.append({"title": self.question or "", "content": text})
                self.answer_parts = None
            elif self.date_parts is not None:
                text = "".join(self.date_parts).strip()
                if text and text not in self.group_dates:
                    self.group_dates.append(text)
                self.date_parts = None
            self.capture_depth = None

    def handle_data(self, data):
        if self.skip:
            return
        for parts in (self.title_parts, self.answer_parts, self.date_parts):
            if parts is not None:
                parts.append(data)


def extract(path):
    parser = JournalHTML()
    parser.feed(Path(path).read_text(encoding="utf-8"))
    return {"answers": parser.answers, "visible_date_labels": parser.group_dates}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html")
    cli.add_argument("-o", "--output")
    args = cli.parse_args()
    result = json.dumps(extract(args.html), ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(result + "\n", encoding="utf-8")
    else:
        print(result)
