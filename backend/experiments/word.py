"""Render only approved fields from a frozen comparison, never a raw batch."""

from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .comparison import change_summary, policy_value

NAMES = {
    "recall": "Recall",
    "precision": "Precision",
    "faithfulness": "Faithfulness",
    "relevancy": "Relevancy",
}
CAUSES = {
    "retrieval_miss": "漏检",
    "context_lost": "上下文丢失",
    "generation_omission": "生成遗漏",
    "insufficient_evidence": "证据不足，暂不归因",
}
SIDES = {"baseline": "基线", "experiment": "实验", "alignment": "两轮"}
REASONS = {
    "missing_case": "缺题",
    "index_version_mismatch": "索引版本不一致",
    "multi_turn_unsupported": "多轮单列",
    "case_changed": "题目、历史或标注不一致",
    "anchor_unaligned": "原文锚点未对齐",
    "missing_ranking": "缺排名",
    "context_missing": "缺少生成上下文",
    "judge_disabled": "裁判未运行",
    "judge_failed": "裁判失败",
    "expected_no_evidence": "预期无证据",
    "no_facts": "无可判事实",
    "execution_failed": "执行失败",
    "missing_score_value": "缺分值",
    "not_applicable": "不适用",
    "missing": "缺失",
    "not_run": "未运行",
    "failed": "失败",
    "invalid_score": "无有效分值",
}


def number(value, signed=False):
    if value is None:
        return "—"
    # Match the dashboard's toFixed(3), including exact half-way values.
    rounded = Decimal(value).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return ("+" if signed and value > 0 else "") + str(rounded)


def table(doc, rows, widths):
    grid = doc.add_table(rows=0, cols=len(widths))
    grid.autofit = False
    for col, width in zip(grid.columns, widths, strict=True):
        col.width = Cm(width)
    for i, values in enumerate(rows):
        row = grid.add_row()
        props = row._tr.get_or_add_trPr()
        props.append(OxmlElement("w:cantSplit"))
        if i == 0:
            props.append(OxmlElement("w:tblHeader"))
        for j, (cell, value) in enumerate(zip(row.cells, values, strict=True)):
            cell.width = Cm(widths[j])
            shade = OxmlElement("w:shd")
            shade.set(qn("w:fill"), "19445A" if not i else ("EAF3F6" if i % 2 else "F6F9FA"))
            cell._tc.get_or_add_tcPr().append(shade)
            para = cell.paragraphs[0]
            para.paragraph_format.space_after = Pt(3)
            para.paragraph_format.space_before = Pt(3)
            run = para.add_run(str(value))
            run.bold = not i
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor.from_string("FFFFFF" if not i else "173749")


def render(report: dict) -> bytes:
    doc = Document()
    doc.core_properties.author = "QualityGuardian"
    doc.core_properties.title = "检索与回答质量调优报告"
    section = doc.sections[0]
    section.page_height, section.page_width = Cm(29.7), Cm(21)
    section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Cm(2)
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    style.paragraph_format.space_after = Pt(3)
    style.paragraph_format.line_spacing = 1.08
    # Keep the configured line height on Word installations using an East Asian grid.
    grid = OxmlElement("w:snapToGrid")
    grid.set(qn("w:val"), "0")
    style.element.get_or_add_pPr().insert_element_before(grid, "w:spacing")
    for name, size in (("Normal", 10.5), ("Title", 21), ("Heading 1", 14)):
        s = doc.styles[name]
        s.font.name, s.font.size = "Calibri", Pt(size)
        s.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "微软雅黑")
        if name != "Normal":
            s.font.color.rgb = RGBColor.from_string("19445A")
            s.paragraph_format.space_before = Pt(7)
            s.paragraph_format.space_after = Pt(4)
    section.header.paragraphs[0].text = (
        "质量卫士    /    R3                                    实验 " + report["experiment_id"]
    )
    footer = section.footer.paragraphs[0]
    footer.add_run("各项独立取交集，破折号表示无有效分值。                                        ")
    page = OxmlElement("w:fldSimple")
    page.set(qn("w:instr"), "PAGE")
    footer._p.append(page)
    doc.add_heading(doc.core_properties.title, 0)
    scenarios = {
        "all": "全部场景",
        "direct": "单跳",
        "multi_hop": "多跳",
        "refusal": "拒答",
        "coreference": "指代消解",
    }
    factors = report.get("change_summary") or change_summary(
        report["changed_factors"], report.get("other_changes", [])
    )
    doc.add_paragraph(f"{scenarios[report['scenario']]}    /    检测到的变化  {factors}")
    doc.add_paragraph(report["conclusion"])
    doc.add_heading("共同有效题对比", 1)
    values = [["指标", "基线", "实验", "差值", "共同有效题数", "排除题数"]]
    for metric, name in NAMES.items():
        m = report["metrics"][metric]
        if metric in ("recall", "precision"):
            name += "@" + str(report["common_k"])
        values.append(
            [
                name,
                number(m["baseline"]),
                number(m["experiment"]),
                number(m["delta"], True),
                m["count"],
                len(m["exclusions"]),
            ]
        )
    table(doc, values, [3.6, 2.4, 2.4, 2.4, 3.4, 2.8])
    doc.add_heading("运行配置", 1)
    for side in ("baseline", "experiment"):
        info = report[side]
        cfg = info["config"]
        state = {None: "未知", True: "开", False: "关"}[cfg["rerank"]]
        mode = "模拟或回放" if cfg["adapter"] == "mock" else "问答接口"
        judge = "已启用" if cfg["judge_status"] == "enabled" else "未运行"
        timeout = cfg.get("policy", {}).get("timeout")
        title = doc.add_paragraph()
        title.paragraph_format.keep_with_next = True
        title.add_run(f"{SIDES[side]}轮  {info['run_id']}    /    {mode}").bold = True
        version = doc.add_paragraph(f"题集 {info['dataset_version_id']}    索引 {info['index_version']}")
        version.paragraph_format.keep_with_next = True
        doc.add_paragraph(
            f"top-k {cfg['top_k'] or '未知'}（请求 {cfg['requested_top_k']}）   计分 k {cfg['k']}"
            f"    分块 {cfg['chunk_size'] or '未知'}    重排{state}    阶段 {cfg['ranking_stage']}"
            f"    裁判{judge}"
            + (f"    超时 {policy_value(timeout)} 秒" if timeout is not None else "")
        )
        if cfg["service_version_ref"] or cfg["judge_model_ref"]:
            doc.add_paragraph(
                f"服务版本标识 {cfg['service_version_ref'] or '未知'}    "
                f"裁判模型标识 {cfg['judge_model_ref'] or '未知'}    "
                f"提示词标识 {cfg['prompt_ref'] or '未知'}"
            )
    doc.add_heading("典型改善与退步", 1)
    for kind, title in (("improvements", "改善"), ("regressions", "退步")):
        if not report[kind]:
            doc.add_paragraph(f"无{title}题。")
        for row in report[kind]:
            side, cause = (
                ("基线", row["baseline_attribution"])
                if kind == "improvements"
                else ("实验", row["attribution"])
            )
            doc.add_paragraph(
                f"{title}    {row['case_id']}    {NAMES[row['metric']]}    "
                f"{number(row['baseline'])} → {number(row['experiment'])}    {side}轮{CAUSES[cause]}"
            )
    if report["limits"]:
        heading = doc.add_heading("解读限制", 1)
        if len(report["trace"]) >= 30 and len(report["limits"]) >= 4:
            heading.paragraph_format.page_break_before = True
        for text in report["limits"]:
            doc.add_paragraph(text)
    doc.add_heading("逐题排除明细", 1)
    if not any(m["exclusions"] for m in report["metrics"].values()):
        doc.add_paragraph("四项指标均无排除。")
    for metric, name in NAMES.items():
        exclusions = report["metrics"][metric]["exclusions"]
        groups = {}
        for row in exclusions:
            reason = "、".join(
                SIDES[k] + REASONS[row["reasons"][k]] for k in SIDES if k in row["reasons"]
            )
            groups.setdefault(reason, []).append(row["case_id"])
        for reason, keys in groups.items():
            doc.add_paragraph(f"{name}    {reason}（{len(keys)} 题）    " + "、".join(keys))
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()
