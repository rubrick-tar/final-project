import { createApp } from 'vue'
import { createPinia } from 'pinia'
import PrimeVue from 'primevue/config'
import App from './App.vue'
import router from './router'
import { MailMatePreset } from './theme'
import './assets/main.css'

createApp(App)
  .use(createPinia())
  .use(router)
  .use(PrimeVue, { theme: { preset: MailMatePreset, options: { darkModeSelector: 'none' } } })
  .mount('#app')
