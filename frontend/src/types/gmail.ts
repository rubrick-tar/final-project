export interface ConnectedAccount {
  id: string
  email_address: string
  created_at: string
  sync_schedule: SyncSchedule
  auto_scan: boolean
  last_synced_at: string | null
  sync_error: string | null
}

export type SyncSchedule = 'off' | 'hourly' | 'every_3h' | 'every_6h' | 'twice_daily'

export const SYNC_SCHEDULES: { value: SyncSchedule; label: string }[] = [
  { value: 'off', label: 'Off (manual only)' },
  { value: 'hourly', label: 'Every hour' },
  { value: 'every_3h', label: 'Every 3 hours' },
  { value: 'every_6h', label: 'Every 6 hours' },
  { value: 'twice_daily', label: 'Twice a day (08:00 and 18:00)' },
]
