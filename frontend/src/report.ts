import { formatCurrency, formatDate, formatNumber, todayInputValue } from './format'
import { PDF_HEIGHT, PDF_WIDTH, type PdfPage } from './pdf'
import type { Maintenance, VehicleReport } from './types'

const PAGE_W = 1240
const PAGE_H = Math.round((PAGE_W * PDF_HEIGHT) / PDF_WIDTH)
const MARGIN = 80
const CONTENT_W = PAGE_W - MARGIN * 2
const ROWS_FIRST_PAGE = 20
const ROWS_NEXT_PAGE = 26
const FONT = 'Arial, "Helvetica Neue", sans-serif'

interface CanvasPage {
  canvas: HTMLCanvasElement
  ctx: CanvasRenderingContext2D
}

function createPage(): CanvasPage {
  const canvas = document.createElement('canvas')
  canvas.width = PAGE_W
  canvas.height = PAGE_H
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('PDF raporu için canvas oluşturulamadı.')
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, PAGE_W, PAGE_H)
  return { canvas, ctx }
}

function fitText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string {
  if (ctx.measureText(text).width <= maxWidth) return text
  let value = text
  while (value.length > 1 && ctx.measureText(`${value}…`).width > maxWidth) {
    value = value.slice(0, -1)
  }
  return `${value}…`
}

function drawSummary(ctx: CanvasRenderingContext2D, report: VehicleReport): void {
  const boxes = [
    { label: 'TOPLAM BAKIM GİDERİ', text: formatCurrency(report.total_cost) },
    { label: 'BAKIM KAYDI', text: formatNumber(report.maintenance_count) },
    { label: 'ORTALAMA MALİYET', text: formatCurrency(report.average_cost) },
  ]
  const gap = 24
  const width = (CONTENT_W - gap * 2) / 3

  boxes.forEach((box, index) => {
    const x = MARGIN + index * (width + gap)
    ctx.fillStyle = '#f8fafc'
    ctx.strokeStyle = '#e2e8f0'
    ctx.lineWidth = 2
    ctx.beginPath()
    ctx.roundRect(x, 220, width, 130, 16)
    ctx.fill()
    ctx.stroke()
    ctx.fillStyle = '#64748b'
    ctx.font = `bold 18px ${FONT}`
    ctx.fillText(box.label, x + 22, 262)
    ctx.fillStyle = '#0f172a'
    ctx.font = `bold 32px ${FONT}`
    ctx.fillText(fitText(ctx, box.text, width - 44), x + 22, 315)
  })

  if (report.by_type.length > 0) {
    const breakdown = report.by_type
      .map((item) => `${item.type}: ${formatCurrency(item.total_cost)}`)
      .join('   •   ')
    ctx.fillStyle = '#475569'
    ctx.font = `20px ${FONT}`
    ctx.fillText(
      `Türlere göre: ${fitText(ctx, breakdown, CONTENT_W - 90)}`,
      MARGIN + 22,
      385,
    )
  }
}

function drawHeader(
  ctx: CanvasRenderingContext2D,
  report: VehicleReport,
  firstPage: boolean,
): void {
  ctx.fillStyle = '#0f172a'
  ctx.fillRect(0, 0, PAGE_W, firstPage ? 180 : 120)

  ctx.fillStyle = '#a5b4fc'
  ctx.font = `bold 22px ${FONT}`
  ctx.fillText('AUTOCARE', MARGIN, firstPage ? 52 : 46)

  ctx.fillStyle = '#ffffff'
  ctx.font = `bold ${firstPage ? 44 : 32}px ${FONT}`
  ctx.fillText('Bakım Geçmişi Raporu', MARGIN, firstPage ? 110 : 94)

  const vehicle = report.vehicle
  ctx.fillStyle = '#cbd5e1'
  ctx.font = `24px ${FONT}`
  ctx.fillText(
    `${vehicle.plate} · ${vehicle.brand} ${vehicle.model} · ${vehicle.year}`,
    MARGIN,
    firstPage ? 152 : 108,
  )

  ctx.textAlign = 'right'
  ctx.fillStyle = '#cbd5e1'
  ctx.font = `20px ${FONT}`
  ctx.fillText(
    `Oluşturulma: ${formatDate(todayInputValue())}`,
    PAGE_W - MARGIN,
    firstPage ? 52 : 46,
  )
  ctx.textAlign = 'left'
}

function drawTableHeader(ctx: CanvasRenderingContext2D, y: number): void {
  ctx.fillStyle = '#eef2ff'
  ctx.fillRect(MARGIN, y, CONTENT_W, 54)
  ctx.fillStyle = '#3730a3'
  ctx.font = `bold 19px ${FONT}`
  ctx.fillText('TARİH', MARGIN + 18, y + 34)
  ctx.fillText('BAKIM TÜRÜ', MARGIN + 230, y + 34)
  ctx.fillText('KİLOMETRE', MARGIN + 650, y + 34)
  ctx.textAlign = 'right'
  ctx.fillText('MALİYET', PAGE_W - MARGIN - 18, y + 34)
  ctx.textAlign = 'left'
}

function drawRow(ctx: CanvasRenderingContext2D, item: Maintenance, y: number): void {
  ctx.fillStyle = item.id % 2 === 0 ? '#f8fafc' : '#ffffff'
  ctx.fillRect(MARGIN, y, CONTENT_W, 52)
  ctx.fillStyle = '#334155'
  ctx.font = `22px ${FONT}`
  ctx.fillText(formatDate(item.date), MARGIN + 18, y + 34)
  ctx.fillText(fitText(ctx, item.type, 390), MARGIN + 230, y + 34)
  ctx.fillText(`${formatNumber(item.mileage)} km`, MARGIN + 650, y + 34)
  ctx.textAlign = 'right'
  ctx.font = `bold 22px ${FONT}`
  ctx.fillText(formatCurrency(item.cost), PAGE_W - MARGIN - 18, y + 34)
  ctx.textAlign = 'left'
}

function drawFooter(ctx: CanvasRenderingContext2D, page: number, total: number): void {
  ctx.strokeStyle = '#e2e8f0'
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(MARGIN, PAGE_H - 90)
  ctx.lineTo(PAGE_W - MARGIN, PAGE_H - 90)
  ctx.stroke()
  ctx.fillStyle = '#94a3b8'
  ctx.font = `19px ${FONT}`
  ctx.fillText('AutoCare · Araç bakım takip sistemi', MARGIN, PAGE_H - 50)
  ctx.textAlign = 'right'
  ctx.fillText(`Sayfa ${page} / ${total}`, PAGE_W - MARGIN, PAGE_H - 50)
  ctx.textAlign = 'left'
}

/** Türkçe karakterleri tarayıcı fontuyla çizer; metin PDF'de görüntü olarak korunur. */
export function createVehicleReportPages(
  report: VehicleReport,
  items: Maintenance[],
  filterDescription = '',
): PdfPage[] {
  const groups: Maintenance[][] = []
  let cursor = 0
  while (cursor < items.length) {
    const capacity = groups.length === 0 ? ROWS_FIRST_PAGE : ROWS_NEXT_PAGE
    groups.push(items.slice(cursor, cursor + capacity))
    cursor += capacity
  }
  if (groups.length === 0) groups.push([])

  return groups.map((group, index) => {
    const { canvas, ctx } = createPage()
    const firstPage = index === 0
    drawHeader(ctx, report, firstPage)

    let y = firstPage ? 200 : 140
    if (firstPage) {
      drawSummary(ctx, report)
      y = filterDescription ? 455 : 415
      if (filterDescription) {
        ctx.fillStyle = '#fffbeb'
        ctx.fillRect(MARGIN, 405, CONTENT_W, 46)
        ctx.fillStyle = '#92400e'
        ctx.font = `20px ${FONT}`
        ctx.fillText(
          fitText(ctx, `Filtre: ${filterDescription}`, CONTENT_W - 36),
          MARGIN + 18,
          435,
        )
      }
    }

    drawTableHeader(ctx, y)
    y += 54
    group.forEach((item) => {
      drawRow(ctx, item, y)
      y += 52
    })

    if (group.length === 0) {
      ctx.fillStyle = '#64748b'
      ctx.font = `24px ${FONT}`
      ctx.fillText('Bu araç için gösterilecek bakım kaydı yok.', MARGIN + 18, y + 50)
    }

    drawFooter(ctx, index + 1, groups.length)

    return {
      dataUrl: canvas.toDataURL('image/jpeg', 0.92),
      width: canvas.width,
      height: canvas.height,
    }
  })
}
