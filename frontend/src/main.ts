import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './style.css'
import './styles/design-tokens.css'
import 'vant/lib/index.css'
import './styles/vant-overlay-blur.css'
import * as vant from 'vant'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(vant)
app.mount('#app')
