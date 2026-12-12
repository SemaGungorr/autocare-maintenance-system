import assert from 'node:assert/strict'
import { test } from 'node:test'

import { monthLabel } from '../src/format.ts'
import { buildPdf } from '../src/pdf.ts'

// 1x1 piksel JPEG; gerçek PDF üretiminde canvas.toDataURL aynı biçimi verir.
const JPEG =
  'data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwcJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPDs0NDT/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD3+iiigD//2Q=='

const asText = (bytes) => new TextDecoder().decode(bytes)
const page = (dataUrl = JPEG, width = 1, height = 1) => ({ dataUrl, width, height })

test('PDF başlık, içerik ve trailer alanlarını içerir', () => {
  const bytes = buildPdf([page()])
  const text = asText(bytes)

  assert.ok(text.startsWith('%PDF-1.4'))
  assert.match(text, /\/Type \/Catalog/)
  assert.match(text, /\/Type \/Pages[\s\S]*\/Count 1/)
  assert.match(text, /\/Subtype \/Image/)
  assert.match(text, /\/Filter \/DCTDecode/)
  assert.match(text, /\/Root 1 0 R/)
  assert.ok(text.trimEnd().endsWith('%%EOF'))
})

test('çok sayfalı PDF doğru sayfa sayısını ve xref konumunu yazar', () => {
  const bytes = buildPdf([page(), page(), page()])
  const text = asText(bytes)

  assert.match(text, /\/Count 3/)
  assert.match(text, /\/Size 12 \/Root 1 0 R/) // 2 sabit + 3 x 3 nesne + nesne 0
  assert.equal((text.match(/\/Type \/Page\b/g) ?? []).length, 3)

  const marker = text.lastIndexOf('startxref\n')
  const offset = Number(text.slice(marker + 'startxref\n'.length).split('\n')[0])
  assert.equal(text.slice(offset, offset + 4), 'xref')
  assert.match(text.slice(offset), /xref\n0 12\n/)
})

test('JPEG verisi PDF içine ikili olarak yerleştirilir', () => {
  const bytes = buildPdf([page()])
  let jpegStart = -1
  for (let i = 0; i < bytes.length - 1; i += 1) {
    if (bytes[i] === 0xff && bytes[i + 1] === 0xd8) {
      jpegStart = i
      break
    }
  }
  assert.ok(jpegStart > 0)
  assert.equal(bytes[jpegStart], 0xff)
  assert.equal(bytes[jpegStart + 1], 0xd8)
})

test('boş veya JPEG olmayan girdi hata verir', () => {
  assert.throws(() => buildPdf([]), /en az bir sayfa/)
  assert.throws(
    () => buildPdf([page('data:image/png;base64,AAAA')]),
    /JPEG görüntü bekleniyor/,
  )
})

test('ay etiketleri Türkçe üretilir', () => {
  assert.equal(monthLabel('2026-11'), 'Kas 26')
  assert.equal(monthLabel('2026-11', false), 'Kasım 2026')
  assert.equal(monthLabel('2026-01'), 'Oca 26')
  assert.equal(monthLabel('2025-08', false), 'Ağustos 2025')
})
