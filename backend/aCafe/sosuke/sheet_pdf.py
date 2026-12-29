"""
くまの情報提供書のPDF(A4)。reportlab で描く。クマの手形も画像を使わず線と丸で描く。

載せるのは、本人が確認して手形を押した内容だけ:
- 希死念慮の欄は include_suicidal=True のときだけ。載せないときは欄ごと出さない
  (「載せていません」と書くと、書かなかったこと自体が伝わってしまうため)
- 書いていない欄は出さない。代わりに、書かれていない=問題がない、ではないことを必ず添える
"""
import io
import logging
import random
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils import timezone
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.platypus import Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .info_sheet import FIELDS, SUICIDAL

logger = logging.getLogger(__name__)

INK = HexColor("#2c2420")
SUB = HexColor("#6b5a4c")
LINE = HexColor("#c5a572")
PAPER = HexColor("#faf6ec")
STAMP = HexColor("#a63d2f")

SEVERITY_LABELS = {1: "少し", 2: "まあまあ", 3: "けっこう", 4: "かなり", 5: "とても"}

TITLE = "くまの情報提供書"
SUBTITLE = "ご本人のメモです(医師が作成する診療情報提供書ではありません)"
# made_by ごとの作り方の説明
HOW_MADE = {
    "ai": "このメモは、オンライン喫茶「くまの隠れ家」での会話をもとにAIが下書きし、ご本人が確認・修正したものです。",
    "pickup": "このメモは、オンライン喫茶「くまの隠れ家」での会話からご本人の言葉を拾い、ご本人が確認・修正したものです。",
}
FOOTNOTES = [
    "診断や医学的な評価ではありません。",
    "書かれていないことは「ない」という意味ではありません。気になる点は、ご本人に直接おたずねください。",
]


def _font():
    """(フォント名, 使える文字の表 or None)。日本語フォントが無ければ、埋め込まないPDF標準の日本語書体を使う。"""
    name = "KumaSheet"
    if name not in pdfmetrics.getRegisteredFontNames():
        try:
            pdfmetrics.registerFont(TTFont(name, settings.INFO_SHEET_FONT))
        except (TTFError, OSError):
            logger.warning("フォント %s が使えないので、PDF標準の日本語書体で代用します", settings.INFO_SHEET_FONT)
            fallback = "HeiseiKakuGo-W5"
            pdfmetrics.registerFont(UnicodeCIDFont(fallback))
            return fallback, None
    return name, pdfmetrics.getFont(name).face.charToGlyph


def _included(sheet, field):
    return field != SUICIDAL or sheet.include_suicidal is True


def visible_fields(sheet):
    """PDFに載せる欄 [(項目名, 見出し, 本文, 発言)]。"""
    rows = []
    for name, label, _hint in FIELDS:
        text = getattr(sheet, name).strip()
        if text and _included(sheet, name):
            quotes = [q for q in sheet.quotes.get(name, []) if not q.get("hidden")]
            # 本文が発言そのままのとき(AIがまとめなかったとき)は、同じ言葉を二度載せない
            quotes = [q for q in quotes if q["text"] not in text]
            rows.append((name, label, text, quotes))
    return rows


def has_content(sheet):
    return bool(visible_fields(sheet))


class PawStamp(Flowable):
    """クマの手形。sheet ごとに、傾きとインクのかすれを少しだけ変える。"""

    def __init__(self, seed, size=34 * mm):
        super().__init__()
        self.width = self.height = size
        self.seed = seed

    def draw(self):
        c = self.canv
        rng = random.Random(self.seed)
        unit = self.width / 100.0  # 100×100 の座標で描く
        c.saveState()
        c.translate(self.width / 2, self.height / 2)
        c.rotate(rng.uniform(-12, -5))
        c.scale(unit, unit)
        c.translate(-50, -50)
        c.setFillColor(STAMP)
        c.setStrokeColor(STAMP)

        # 手のひら(横に広い)
        pad = c.beginPath()
        pad.moveTo(16, 34)
        pad.curveTo(12, 54, 32, 60, 50, 58)
        pad.curveTo(68, 60, 88, 54, 84, 34)
        pad.curveTo(82, 18, 66, 22, 50, 20)
        pad.curveTo(34, 22, 18, 18, 16, 34)
        pad.close()
        c.drawPath(pad, stroke=0, fill=1)
        # 指5本と爪
        for x, y, angle in [(15, 61, 24), (31, 72, 11), (50, 76, 0), (69, 72, -11), (85, 61, -24)]:
            c.saveState()
            c.translate(x, y)
            c.rotate(angle)
            c.ellipse(-7.2, -8.5, 7.2, 8.5, stroke=0, fill=1)
            claw = c.beginPath()
            claw.moveTo(-2.2, 11)
            claw.curveTo(-1.5, 15, -0.5, 18, 0, 20)
            claw.curveTo(0.5, 18, 1.5, 15, 2.2, 11)
            claw.close()
            c.drawPath(claw, stroke=0, fill=1)
            c.restoreState()
        # インクのかすれ
        c.setFillColor(HexColor("#ffffff"))
        for _ in range(90):
            r = rng.uniform(0.25, 0.9)
            c.circle(rng.uniform(8, 92), rng.uniform(20, 84), r, stroke=0, fill=1)
        c.restoreState()


def render(sheet):
    """情報提供書1通をPDFのバイト列にする。"""
    font, glyphs = _font()

    def t(text):
        # フォントに無い文字(絵文字など)は □ にする。そのままだと消えて、文が変わって見えるため
        if glyphs is not None:
            text = "".join(
                "" if ch in "\ufe0f\u200d" else ch if ord(ch) in glyphs else "□" for ch in text
            )
        return escape(text)

    def style(name, size, leading, color=INK, **kwargs):
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading, textColor=color,
                              wordWrap="CJK", **kwargs)

    title = style("title", 20, 26)
    subtitle = style("subtitle", 10, 14, SUB)
    label = style("label", 10, 15, SUB)
    body = style("body", 11, 16.5)
    main = style("main", 13, 20)
    quote = style("quote", 10, 14, SUB, leftIndent=3 * mm)
    small = style("small", 10, 14, SUB)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, title=TITLE, author="", leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
    )
    width = doc.width - 12  # 枠の内側の余白(左右6ptずつ)を除いた幅

    def date(value):
        return f"{value.year}年{value.month}月{value.day}日"

    stamped = timezone.localtime(sheet.stamped_at or timezone.now()).date()
    meta = [f"作成日: {date(stamped)}", f"もとにした会話: {date(sheet.period_from)}〜{date(sheet.period_to)}"]
    if sheet.person_name:
        meta.insert(0, f"名前: {sheet.person_name}")
    if sheet.severity:
        meta.append(f"困っている度合い(ご本人が選択): {sheet.severity} / 5({SEVERITY_LABELS[sheet.severity]})")

    # 1ページ目の上: 左に題名と日付、右に手形(どんなに長くなっても、手形は必ず1ページ目に来る)
    sign = style("sign", 9, 12, STAMP, alignment=1)
    header = Table(
        [[
            [Paragraph(TITLE, title), Paragraph(SUBTITLE, subtitle), Spacer(1, 3 * mm),
             *[Paragraph(t(m), small) for m in meta]],
            [PawStamp(sheet.pk), Paragraph("本人が確認しました", sign)],
        ]],
        colWidths=[width - 38 * mm, 38 * mm],
    )
    header.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "CENTER"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))
    story = [header, Spacer(1, 3 * mm)]

    def quote_paragraphs(quotes):
        result = []
        for q in quotes:
            _year, month, day = q["date"].split("-")
            result.append(Paragraph(t(f"{int(month)}/{int(day)}「{q['text']}」"), quote))
        return result

    def paragraphs(text, paragraph_style):
        """改行ごとに1段落にする(1つの大きな段落だと、長い欄がページをまたげずエラーになる)。"""
        return [Paragraph(t(line) or "&nbsp;", paragraph_style) for line in text.split("\n")]

    def main_box(heading, contents):
        table = Table([[Paragraph(heading, label)], *[[p] for p in contents]], colWidths=[width])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), PAPER),
            ("BOX", (0, 0), (-1, -1), 1, LINE),
            ("LEFTPADDING", (0, 0), (-1, -1), 5 * mm),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5 * mm),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, 0), 3 * mm),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 4 * mm),
        ]))
        return table

    def two_columns(heading, contents):
        cells = [["", p] for p in contents]
        cells[0][0] = Paragraph(heading, label)
        table = Table(cells, colWidths=[46 * mm, width - 46 * mm])
        table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, -1), (-1, -1), 0.5, LINE),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2 * mm),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, 0), 2 * mm),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 2.4 * mm),
        ]))
        return table

    for name, heading, text, quotes in visible_fields(sheet):
        if name == "mainComplaint":
            story += [main_box(heading, paragraphs(text, main) + quote_paragraphs(quotes)), Spacer(1, 4 * mm)]
        else:
            story.append(two_columns(heading, paragraphs(text, body) + quote_paragraphs(quotes)))

    activity = sheet.activity or {}
    if sheet.include_activity and activity.get("days"):
        lines = [f"話しに来た日: {activity['days']}日(うち深夜0〜5時に来た日: {activity['late_days']}日)"]
        if activity.get("drinks"):
            lines.append("頼んだ飲みもの: " + "、".join(
                f"{d['name']}×{d['count']}(意味「{d['meaning']}」)" for d in activity["drinks"]
            ))
        story.append(two_columns("お店での過ごし方", paragraphs("\n".join(lines), body)))

    chosen = [i for i in sheet.interpretations if i.get("include")]
    if chosen:
        story += [
            Spacer(1, 5 * mm),
            KeepTogether([
                Paragraph("くまの読み取り(AIの推測です。事実の記録ではありません)", label),
                *[Paragraph(t(f"・{i['text']}"), body) for i in chosen],
            ]),
        ]

    how_made = HOW_MADE.get(sheet.made_by, HOW_MADE["ai"])
    story += [Spacer(1, 5 * mm), KeepTogether([Paragraph(t(n), small) for n in [how_made + FOOTNOTES[0], FOOTNOTES[1]]])]

    def page_number(canvas, document):
        canvas.saveState()
        canvas.setFont(font, 9)
        canvas.setFillColor(SUB)
        canvas.drawCentredString(A4[0] / 2, 9 * mm, f"{TITLE}  {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
    return buffer.getvalue()
