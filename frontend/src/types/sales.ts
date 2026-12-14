export interface SaleRecord {
  id: string
  serial_number: string
  product: string
  model: string | null
  sold_on: string
  channel: string | null
  order_number: string | null
  customer_email: string | null
  created_at: string
}

export interface SaleRecordPage {
  items: SaleRecord[]
  total: number
}
