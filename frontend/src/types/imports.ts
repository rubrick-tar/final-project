export interface CsvRowError {
  row: number
  message: string
}

export interface CsvImportResult {
  created: number
  updated: number
  errors: CsvRowError[]
  dry_run: boolean
}

export type CsvImporter = (content: string, dryRun: boolean) => Promise<CsvImportResult>
