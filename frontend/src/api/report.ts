import { AlignmentType, BorderStyle, Document, HeadingLevel, Packer, Paragraph, Table,
  TableCell, TableRow, TextRun, WidthType } from 'docx'
import { formatChartScore as fmt } from '@/charts/chartTheme'
import { causes, representative, settingsLine, signed, type Comparison } from '@/domain/experiments'
import { reportUrl } from './snapshot'
import { scenarioLabel } from '@/domain/metrics'

// Export only identifiers and the public comparison fields, never raw requests or answers.
export function publicId(value: string) {
  return /^[\p{L}\p{N}._-]{1,96}$/u.test(value) && !/^(sk-|gh[pousr]_|github_pat_|bearer|eyJ)/i.test(value)
    ? value : '已隐藏'
}
const text = (s: string) => new Paragraph({ text: s })
const heading = (s: string) => new Paragraph({ text: s, heading: HeadingLevel.HEADING_1,
  keepNext: true, spacing: { before: 115, after: 60 } })

function table(values: string[][]) {
  const widths = [2310, 1490, 1490, 1510, 2560]
  const border = { style: BorderStyle.SINGLE, size: 4, color: 'D9D9D9' }
  return new Table({
    width: { size: 9360, type: WidthType.DXA }, columnWidths: widths,
    borders: { top: border, bottom: border, left: border, right: border, insideHorizontal: border, insideVertical: border },
    margins: { left: 100, right: 100, top: 65, bottom: 65 },
    rows: values.map((row, i) => new TableRow({
      tableHeader: i === 0, cantSplit: true,
      children: row.map((value, j) => new TableCell({
        width: { size: widths[j], type: WidthType.DXA },
        shading: { fill: !i ? 'E3EBEF' : i % 2 ? 'FFFFFF' : 'F6F8FA' },
        children: [new Paragraph({
          alignment: j ? AlignmentType.RIGHT : AlignmentType.LEFT, spacing: { after: 0 },
          children: [new TextRun({ text: value, bold: !i, size: 21 })],
        })],
      })),
    })),
  })
}

export function reportDocument(c: Comparison, sample: boolean) {
  const title = '检索与回答质量调优报告'
  const font = { ascii: 'Times New Roman', hAnsi: 'Times New Roman', eastAsia: '宋体' }
  const body = [
    new Paragraph({ text: title, heading: HeadingLevel.TITLE, keepNext: true }),
    text((sample ? '离线合成样例，仅用于演示。' : '本机批次记录。') +
      (c.scenario === 'all' ? '全部场景' : scenarioLabel(c.scenario)) + '，' + c.factor + '。'),
    heading('运行配置'),
    ...[c.baseline, c.experiment].flatMap((b,i) => [
      text((i ? '实验轮 ' : '基线轮 ') + publicId(b.batchId) + '，题集 ' + publicId(b.datasetVersion)
        + '，索引 ' + publicId(b.indexVersion) + '。'),
      text(settingsLine(b) + '，排名阶段 ' + publicId(b.settings?.stage ?? '未知') + '。'),
    ]),
    heading('共同有效题对比'),
    table([['指标', '基线', '实验', '差值', '共同有效题数'],
      ...c.rows.map(r => [r.label.replace('@k', '@' + c.cut), fmt(r.baseline), fmt(r.experiment),
        signed(r.delta), String(r.count)])]),
    heading('排除明细'),
    ...c.rows.map(r => text(r.label + '　' + (r.exclusions.map(x =>
      publicId(x.id) + '（' + x.reason + '）').join('，') || '无排除'))),
    heading('典型改善与退步'),
    ...[c.gains, c.drops].flatMap((rows,i) => rows.length ? representative(rows).map(x =>
      text((i ? '退步' : '改善') + '　' + publicId(x.id) + '　' + x.label + '　' + fmt(x.before) +
        ' → ' + fmt(x.after) + (i ? '　' + causes[x.cause] : ''))) : [text(i ? '无退步题。' : '无改善题。')]),
    heading('限制与结论'), ...c.limits.map(text), text(c.conclusion),
  ]
  return new Document({
    creator: 'QualityGuardian', title,
    styles: { default: {
      document: { run: { font, size: 24 }, paragraph: { spacing: { line: 256, after: 64 } } },
      title: { run: { font, size: 36, color: '000000', bold: true } },
      heading1: { run: { font, size: 30, color: '000000', bold: true } },
    } },
    sections: [{ properties: { page: { size: { width: 12240, height: 15840 },
      margin: { left: 1440, right: 1440, top: 1440, bottom: 1440 } } }, children: body }],
  })
}

export async function downloadReport(c: Comparison, sample: boolean) {
  let file: Blob
  if (sample) file = await Packer.toBlob(reportDocument(c, true))
  else {
    if (!c.snapshotId) throw Error('缺少实验快照')
    const response = await fetch(reportUrl(c.snapshotId) + '.docx')
    if (!response.ok || !response.headers.get('content-type')?.includes('wordprocessingml.document')) {
      throw Error('无法获取 Word 报告')
    }
    file = await response.blob()
    if (!file.size) throw Error('Word 报告为空')
  }
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  link.download = '调优报告-' + publicId(c.baseline.batchId) + '-' + publicId(c.experiment.batchId) + '.docx'
  try {
    document.body.append(link)
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
  }
}
