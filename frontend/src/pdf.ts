/** Bağımlılıksız PDF yazıcı: canvas çıktısını JPEG olarak tek sayfaya gömer. */
export interface PdfPage {
  dataUrl: string
  width: number
  height: number
}

export const PDF_WIDTH = 595.28
export const PDF_HEIGHT = 841.89

type PdfPart = string | Uint8Array

class ByteWriter {
  private chunks: Uint8Array[] = []
  private size = 0
  private encoder = new TextEncoder()

  write(part: PdfPart): void {
    const bytes = typeof part === 'string' ? this.encoder.encode(part) : part
    this.chunks.push(bytes)
    this.size += bytes.length
  }

  get offset(): number {
    return this.size
  }

  toBytes(): Uint8Array {
    const result = new Uint8Array(this.size)
    let cursor = 0
    for (const chunk of this.chunks) {
      result.set(chunk, cursor)
      cursor += chunk.length
    }
    return result
  }
}

function jpegBytes(dataUrl: string): Uint8Array {
  if (!dataUrl.startsWith('data:image/jpeg;base64,')) {
    throw new Error('PDF için JPEG görüntü bekleniyor.')
  }
  const binary = atob(dataUrl.slice('data:image/jpeg;base64,'.length))
  const bytes = new Uint8Array(binary.length)
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index)
  }
  return bytes
}

/** Geçerli, tek/çok sayfalı bir PDF dosyasının baytlarını üretir. */
export function buildPdf(pages: PdfPage[]): Uint8Array {
  if (pages.length === 0) throw new Error('PDF için en az bir sayfa gerekli.')

  const images = pages.map((page) => jpegBytes(page.dataUrl))
  const objects: Array<PdfPart | PdfPart[] | undefined> = []
  const kids = pages.map((_, index) => `${3 + index * 3} 0 R`).join(' ')

  objects[1] = '<< /Type /Catalog /Pages 2 0 R >>'
  objects[2] = `<< /Type /Pages /Kids [${kids}] /Count ${pages.length} >>`

  pages.forEach((page, index) => {
    const pageNumber = 3 + index * 3
    const contentNumber = pageNumber + 1
    const imageNumber = pageNumber + 2
    const content = `q\n${PDF_WIDTH} 0 0 ${PDF_HEIGHT} 0 0 cm\n/Im0 Do\nQ\n`

    objects[pageNumber] =
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PDF_WIDTH} ${PDF_HEIGHT}] ` +
      `/Resources << /XObject << /Im0 ${imageNumber} 0 R >> >> ` +
      `/Contents ${contentNumber} 0 R >>`
    objects[contentNumber] =
      `<< /Length ${new TextEncoder().encode(content).length} >>\nstream\n${content}endstream`
    objects[imageNumber] = [
      `<< /Type /XObject /Subtype /Image /Width ${page.width} /Height ${page.height} ` +
        `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode ` +
        `/Length ${images[index].length} >>\nstream\n`,
      images[index],
      '\nendstream',
    ]
  })

  const writer = new ByteWriter()
  writer.write('%PDF-1.4\n')
  writer.write(new Uint8Array([0xe2, 0xe3, 0xcf, 0xd3, 0x0a]))

  const offsets: number[] = []
  for (let number = 1; number < objects.length; number += 1) {
    offsets[number] = writer.offset
    writer.write(`${number} 0 obj\n`)
    const value = objects[number]
    for (const part of Array.isArray(value) ? value : [value]) {
      writer.write(part ?? '')
    }
    writer.write('\nendobj\n')
  }

  const xrefOffset = writer.offset
  writer.write(`xref\n0 ${objects.length}\n`)
  writer.write('0000000000 65535 f \n')
  for (let number = 1; number < objects.length; number += 1) {
    writer.write(`${String(offsets[number]).padStart(10, '0')} 00000 n \n`)
  }
  writer.write(
    `trailer\n<< /Size ${objects.length} /Root 1 0 R >>\n` +
      `startxref\n${xrefOffset}\n%%EOF\n`,
  )

  return writer.toBytes()
}

export function downloadPdf(pages: PdfPage[], filename: string): void {
  const bytes = buildPdf(pages)
  const url = URL.createObjectURL(
    new Blob([bytes as BlobPart], { type: 'application/pdf' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
