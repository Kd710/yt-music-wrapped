# render_reports.py — HTML + PDF Wrapped Generator
import json
import datetime
from pathlib import Path
from jinja2 import Template
import matplotlib.pyplot as plt
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import letter

# --------------------------
# Load JSON Report
# --------------------------

def load_report(json_path: Path):
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)

# --------------------------
# HTML Template (Jinja2)
# --------------------------

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>YouTube Music Wrapped - {{ title }}</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            background: #111;
            color: white;
            padding: 40px;
        }
        h1 { color: #ff4d4d; font-size: 40px; }
        h2 { color: #ff8080; }
        .section {
            margin-bottom: 40px;
            padding: 20px;
            background: #1d1d1d;
            border-radius: 12px;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 10px;
        }
        td {
            padding: 10px;
            border-bottom: 1px solid #333;
        }
    </style>
</head>
<body>

<h1>YouTube Music Wrapped</h1>
<h2>{{ title }}</h2>

<div class="section">
    <h2>Total Minutes Listened</h2>
    <p>{{ total_minutes }} minutes</p>
</div>

<div class="section">
    <h2>Top Songs</h2>
    <table>
        {% for song, count in top_songs %}
        <tr><td>{{ loop.index }}.</td><td>{{ song }}</td><td>{{ count }} plays</td></tr>
        {% endfor %}
    </table>
</div>

<div class="section">
    <h2>Top Artists</h2>
    <table>
        {% for artist, count in top_artists %}
        <tr><td>{{ loop.index }}.</td><td>{{ artist }}</td><td>{{ count }} plays</td></tr>
        {% endfor %}
    </table>
</div>

{% if top_albums %}
<div class="section">
    <h2>Top Albums</h2>
    <table>
        {% for album, count in top_albums %}
        <tr><td>{{ loop.index }}.</td><td>{{ album }}</td><td>{{ count }} plays</td></tr>
        {% endfor %}
    </table>
</div>
{% endif %}

<img src="chart.png" width="600">

</body>
</html>
"""

# --------------------------
# Generate Chart (Matplotlib)
# --------------------------

def generate_chart(report, output_path):
    labels = []
    values = []

    for (name, count) in report["top_songs"][:5]:
        labels.append(name)
        values.append(count)

    plt.figure(figsize=(8, 5))
    plt.barh(labels, values)
    plt.xlabel("Plays")
    plt.ylabel("Top Songs")
    plt.title("Top 5 Songs")
    plt.tight_layout()

    plt.savefig(output_path)
    plt.close()

# --------------------------
# Generate HTML Report
# --------------------------

def generate_html(report_json_path: Path, output_html: Path):
    report = load_report(report_json_path)

    # yearly or monthly title
    if "month" in report:
        title = f"{report['month']}/{report['year']}"
    else:
        title = f"Year {report['year']}"

    # Chart generation
    chart_path = output_html.parent / "chart.png"
    generate_chart(report, chart_path)

    template = Template(HTML_TEMPLATE)
    html_output = template.render(
        title=title,
        total_minutes=round(report["total_minutes"], 2),
        top_songs=report["top_songs"],
        top_artists=report["top_artists"],
        top_albums=report.get("top_albums")
    )

    output_html.write_text(html_output, encoding="utf-8")
    print("HTML report generated →", output_html)

# --------------------------
# Generate PDF Report
# --------------------------

def generate_pdf(report_json_path: Path, output_pdf: Path):
    report = load_report(report_json_path)

    if "month" in report:
        title = f"YouTube Music Monthly Wrapped - {report['month']}/{report['year']}"
    else:
        title = f"YouTube Music Yearly Wrapped - {report['year']}"

    chart_path = output_pdf.parent / "chart.png"
    generate_chart(report, chart_path)

    doc = SimpleDocTemplate(str(output_pdf), pagesize=letter)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(title, styles["Title"]))
    story.append(Spacer(1, 20))
    story.append(Paragraph(f"Total minutes listened: {round(report['total_minutes'],2)}", styles["Normal"]))
    story.append(Spacer(1, 20))

    story.append(Paragraph("<b>Top Songs:</b>", styles["Heading2"]))
    for idx, (song, count) in enumerate(report["top_songs"], start=1):
        story.append(Paragraph(f"{idx}. {song} — {count} plays", styles["Normal"]))

    story.append(Spacer(1, 20))
    story.append(Paragraph("<b>Top Artists:</b>", styles["Heading2"]))
    for idx, (artist, count) in enumerate(report["top_artists"], start=1):
        story.append(Paragraph(f"{idx}. {artist} — {count} plays", styles["Normal"]))

    if "top_albums" in report:
        story.append(Spacer(1, 20))
        story.append(Paragraph("<b>Top Albums:</b>", styles["Heading2"]))
        for idx, (album, count) in enumerate(report["top_albums"], start=1):
            story.append(Paragraph(f"{idx}. {album} — {count} plays", styles["Normal"]))

    story.append(Spacer(1, 30))
    story.append(Image(str(chart_path), width=400, height=300))

    doc.build(story)
    print("PDF report generated →", output_pdf)

# --------------------------
# Main entry point
# --------------------------

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print("Usage:")
        print(" python render_reports.py report.json output.html")
        print(" python render_reports.py report.json output.pdf")
        sys.exit(1)

    report_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])

    if output_path.suffix == ".html":
        generate_html(report_path, output_path)
    elif output_path.suffix == ".pdf":
        generate_pdf(report_path, output_path)
    else:
        print("Output file must end in .html or .pdf")
