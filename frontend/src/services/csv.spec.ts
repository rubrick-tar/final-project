import { describe, expect, it } from 'vitest'
import { MAX_CSV_BYTES, readCsvFile } from './csv'

describe('readCsvFile', () => {
  it('returns the text of the file', async () => {
    const file = new File(['product,months\nPrinter,24\n'], 'rules.csv', { type: 'text/csv' })
    expect(await readCsvFile(file)).toBe('product,months\nPrinter,24\n')
  })

  it('rejects an empty file', async () => {
    await expect(readCsvFile(new File(['  \n'], 'rules.csv'))).rejects.toThrow('The file is empty.')
  })

  it('rejects a file that is too large', async () => {
    const file = new File(['a'.repeat(MAX_CSV_BYTES + 1)], 'rules.csv')
    await expect(readCsvFile(file)).rejects.toThrow('The file is larger than 1 MB.')
  })
})
