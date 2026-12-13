export const CASE_TYPES = [
  'Warranty Claim',
  'Return Request',
  'Repair Status Inquiry',
  'Replacement Request',
  'Warranty Inquiry',
  'Other',
]

export const CASE_STATUSES = [
  'New',
  'Waiting for Information',
  'Under Review',
  'Approved',
  'Rejected',
  'In Repair',
  'Resolved',
  'Closed',
]

export const WARRANTY_STATUSES = ['Potentially Eligible', 'Expired', 'Insufficient Information', 'Requires Manual Review']

export interface RmaCase {
  id: string
  number: number
  case_type: string
  status: string
  customer_name: string | null
  customer_email: string | null
  product_name: string | null
  product_model: string | null
  serial_number: string | null
  purchase_date: string | null
  proof_of_purchase: boolean
  issue_description: string | null
  desired_resolution: string | null
  warranty_status: string | null
  created_at: string
  updated_at: string
}

export interface CaseChanges {
  customer_name: string
  customer_email: string
  product_name: string
  product_model: string
  serial_number: string
  purchase_date: string | null
  proof_of_purchase: boolean
  issue_description: string
  desired_resolution: string
}

export interface CaseEmail {
  id: string
  sender: string
  subject: string
  snippet: string | null
  body: string | null
  received_at: string
}

export interface CaseDetail extends RmaCase {
  warranty_reasons: string[]
  missing_info: string[]
  emails: CaseEmail[]
}

export interface CasePage {
  items: RmaCase[]
  total: number
}

export interface CaseStats {
  total: number
  by_status: Record<string, number>
  by_type: Record<string, number>
  by_warranty: Record<string, number>
  needs_attention: number
}

export interface CaseFilters {
  q: string
  caseType: string
  status: string
}

export interface ScanResult {
  scanned: number
  cases_created: number
  failed: number
  remaining: number
  stopped_by_limit: boolean
}
