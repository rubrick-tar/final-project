export const MAX_CSV_BYTES = 1_000_000

export async function readCsvFile(file: File): Promise<string> {
  if (file.size > MAX_CSV_BYTES) throw new Error('The file is larger than 1 MB.')
  const text = await file.text()
  if (!text.trim()) throw new Error('The file is empty.')
  return text
}
