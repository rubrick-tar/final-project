import { defineStore } from 'pinia'

export const useAppStore = defineStore('app', {
  state: () => ({ name: 'AI MailMate' }),
})
