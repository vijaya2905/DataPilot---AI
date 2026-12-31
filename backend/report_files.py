"""Render the same report sections to in-memory PDF and Excel documents."""
from io import BytesIO
from pathlib import Path
import re
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from .report_charts import render, short

NAVY = "102A43"
TEAL = "047C79"
PALE = "EDF5F8"
BLACK = "213C50"


def display(value):
    if value is None:
        return "N/A"
    if isinstance(value,float):
        return f"{value:,.6g}"
    if isinstance(value,int):
        return f"{value:,}"
    return str(value)


def plain(text):
    return re.sub(r"[\x00-\x1f\ufffe\uffff]", " ", str(text))


def pdf(meta, parts):
    from matplotlib import get_data_path
    fonts = Path(get_data_path()) / "fonts" / "ttf"
    for name, file in [("DP","DejaVuSans.ttf"),("DPBold","DejaVuSans-Bold.ttf")]:
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
    stream = BytesIO()
    doc = SimpleDocTemplate(stream,pagesize=A4,leftMargin=40,rightMargin=40,topMargin=73,
                            bottomMargin=58,title=meta["title"],author="DataPilot AI")
    width = doc.width-12

    def text(v, size=9, bold=False, color=BLACK, **options):
        font = "DPBold" if bold else "DP"
        available = pdfmetrics.getFont(font).face.charWidths
        safe = "".join(c if ord(c) in available and ord(c)<=65535 else f"[U+{ord(c):04X}]"
                       for c in plain(display(v)))
        if len(safe) > 700:
            safe = safe[:660]+"... [display shortened]"
        style = ParagraphStyle("body",fontName=font,fontSize=size,leading=size*1.38,
                               textColor=colors.HexColor("#"+color),**options)
        return Paragraph(escape(safe),style)

    def chrome(canvas, document):
        canvas.saveState()
        canvas.setFillColorRGB(.06,.16,.26)
        canvas.rect(0,A4[1]-52,A4[0],52,fill=1,stroke=0)
        canvas.setFillColorRGB(.24,.87,.79)
        canvas.rect(46,A4[1]-35,4,18,fill=1,stroke=0)
        canvas.setFont("DPBold",13)
        canvas.drawString(60,A4[1]-31,"DataPilot AI")
        canvas.setFillColor(colors.white)
        canvas.setFont("DP",9)
        canvas.drawRightString(A4[0]-46,A4[1]-31,"ANALYTICS REPORT    /    "+meta["date"])
        canvas.setStrokeColorRGB(.76,.84,.87)
        canvas.line(46,43,A4[0]-46,43)
        canvas.setFillColorRGB(.2,.34,.45)
        canvas.drawString(46,26,"DataPilot AI    /    "+meta["version"]+" dataset")
        canvas.drawRightString(A4[0]-46,26,f"Page {document.page}")
        canvas.restoreState()

    story = []
    if meta["organization"]:
        story.append(text(meta["organization"],10,True,TEAL,spaceAfter=5))
    story.extend([text(meta["title"],22,True,NAVY,spaceAfter=6),
                  text(meta["version"]+" dataset  /  "+meta["name"],10,True,TEAL,spaceAfter=10)])
    if meta["description"]:
        story.append(text(meta["description"],10,spaceAfter=8))
    for index, part in enumerate(parts,1):
        # Reserve space for the heading and first row, not the entire table.
        story.append(CondPageBreak(355 if not part["rows"] else 162))
        story.append(text(f"{index:02d}   {part['title']}",14,True,NAVY,spaceBefore=13,
                          spaceAfter=6))
        if part["note"]:
            story.append(text(part["note"],9,spaceAfter=7))
        if part["rows"]:
            headings = part["columns"]
            n = len(headings)
            fractions = {1:[1],2:[.35,.65],3:[.5,.25,.25],4:[.34,.3,.18,.18],
                         5:[.25,.29,.14,.15,.17],7:[.25,.10,.13,.13,.13,.13,.13]}[n]
            cells = [[text(c,8,True,"FFFFFF") for c in headings]]
            for row in part["rows"]:
                cells.append([text(v,8.5,alignment=2 if isinstance(v,(int,float)) else 0) for v in row])
            t = Table(cells,colWidths=[width*f for f in fractions],repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#"+TEAL)),
                ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#"+PALE),colors.white]),
                ("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),6),
                ("BOTTOMPADDING",(0,0),(-1,-1),6)]))
            story.append(t)
        for plot in part["plots"]:
            height = 6 if plot[0]=="confusion" else 3.25
            story.append(KeepTogether([Spacer(1,10),text(short(plot[1],155),10,True,TEAL),
                                       Image(render(plot),width=width,height=width*height/7.2)]))
    doc.build(story,onFirstPage=chrome,onLaterPages=chrome)
    return stream.getvalue()


def write(sheet, row, col, value, background=None, bold=False, white=False, size=10):
    cell = sheet.cell(row,col)
    if isinstance(value,str):
        # Force literal strings even when an uploaded cell looks like a formula.
        cell.value = plain(value)
        cell.data_type = "s"
    else:
        cell.value = value
        if isinstance(value,float):
            cell.number_format = "#,##0.0000" if not value or .0001 <= abs(value)<1e10 else "0.0000E+00"
        elif isinstance(value,int):
            cell.number_format = "#,##0"
    cell.font = Font(name="Calibri",size=size,bold=bold,color="FFFFFF" if white else BLACK)
    cell.alignment = Alignment(vertical="center",wrap_text=True)
    if background:
        cell.fill = PatternFill("solid",fgColor=background)


def workbook(meta, parts):
    book = Workbook()
    book.remove(book.active)
    for part in parts:
        sheet = book.create_sheet(part["title"])
        sheet.sheet_view.showGridLines = False
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.sheet_properties.tabColor = TEAL
        headers = part["columns"]
        span = min(7,max(len(headers),4))
        for j in range(1,max(span,len(headers))+1):
            width = 34 if j==1 else 21
            if len(headers)<=2:
                width = 68 if j==2 or len(headers)==1 else 36
            sheet.column_dimensions[get_column_letter(j)].width = width
        lines = ["DataPilot AI   /   "+meta["title"],part["title"]+"   /   "+meta["organization"],
                 meta["name"]+"   /   "+meta["version"]+"   /   "+meta["date"],
                 meta["description"],part["note"]]
        for i,line in enumerate(lines,1):
            if not line:
                sheet.row_dimensions[i].height = 5
                continue
            sheet.merge_cells(start_row=i,start_column=1,end_row=i,end_column=span)
            write(sheet,i,1,line,NAVY if i==1 else PALE,i<=2,i==1,15 if i==1 else 11)
            sheet.row_dimensions[i].height = 27+18*(len(line)//(65 if i==1 else 80))
        if headers:
            sheet.freeze_panes = "B7"
            for j,header in enumerate(headers,1):
                write(sheet,6,j,header,TEAL,True,True)
            sheet.row_dimensions[6].height = 30+15*(max(map(len,headers))//18)
            for i,row in enumerate(part["rows"],7):
                for j,v in enumerate(row,1):
                    write(sheet,i,j,v,PALE if i%2 else None)
                longest = max(len(str(v)) for v in row)
                sheet.row_dimensions[i].height = min(405,22+15*(longest//18))
            sheet.auto_filter.ref = f"A6:{get_column_letter(len(headers))}{6+len(part['rows'])}"
        start = len(part["rows"])+9
        for kind,title,data in part["plots"]:
            sheet.merge_cells(start_row=start,start_column=1,end_row=start,end_column=span)
            write(sheet,start,1,short(title,145),TEAL,True,True)
            sheet.row_dimensions[start].height = 42
            if kind in {"bar","missing"}:
                # Excel-native chart with editable source cells alongside it.
                for i,(name,count) in enumerate(data.items(),start+1):
                    write(sheet,i,6,short(name,20))
                    write(sheet,i,7,int(count))
                chart = BarChart()
                chart.type = "bar"
                chart.legend = None
                chart.add_data(Reference(sheet,min_col=7,min_row=start+1,max_row=start+len(data)))
                chart.set_categories(Reference(sheet,min_col=6,min_row=start+1,max_row=start+len(data)))
                chart.width,chart.height = 16,7.5
                sheet.add_chart(chart,f"A{start+1}")
            else:
                image = ExcelImage(render((kind,title,data)))
                image.width,image.height = 650,542 if kind=="confusion" else 294
                sheet.add_image(image,f"A{start+1}")
            start += 19
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()
