import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './styles/variables.css'
import './styles/global.css'
import './style.css'
import './styles/design-tokens.css'
import './styles/vant-overlay-blur.css'

// 按需导入vant组件
import { Toast, Dialog, Popup, Switch } from 'vant'
import 'vant/lib/toast/style'
import 'vant/lib/dialog/style'
import 'vant/lib/popup/style'
import 'vant/lib/switch/style'

const app = createApp(App)
app.use(createPinia())
app.use(router)

// 注册vant组件
app.use(Toast)
app.use(Dialog)
app.use(Popup)
app.use(Switch)

app.mount('#app')

// 注册Service Worker
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/service-worker.js')
      .then((registration) => {
        console.log('Service Worker 注册成功:', registration.scope);
      })
      .catch((error) => {
        console.log('Service Worker 注册失败:', error);
      });
  });
}
