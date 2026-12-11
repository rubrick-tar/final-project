import { createApp } from 'vue'
import { createPinia } from 'pinia'
import PrimeVue from 'primevue/config'
import App from './App.vue'
import router from './router'
import { WarrantyDeskPreset } from './theme'
import './assets/main.css'

createApp(App)
  .use(createPinia())
  .use(router)
  .use(PrimeVue, { theme: { preset: WarrantyDeskPreset, options: { darkModeSelector: 'none' } } })
  .mount('#app')
