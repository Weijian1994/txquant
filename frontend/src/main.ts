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
        // 检查是否已登录，如果已登录则请求推送通知权限
        const token = localStorage.getItem('token');
        if (token) {
          requestNotificationPermission(registration);
        }
      })
      .catch((error) => {
        console.log('Service Worker 注册失败:', error);
      });
  });
}

// 请求通知权限并订阅推送
async function requestNotificationPermission(registration: ServiceWorkerRegistration) {
  try {
    // 请求通知权限
    const permission = await Notification.requestPermission();
    if (permission === 'granted') {
      console.log('通知权限已授予');
      
      // 生成VAPID公钥（从后端获取）
      const publicKey = 'MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE+pg5DdhbTdlSU1nh+kDAW6Oc0zd2L6XKSX40ZKbPAURYYHbvM/xl9vLLh1TqLUBTMBsSWOVljPeJR0SuWfKfAg==';
      
      // 获取推送订阅
      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(publicKey)
      });
      
      // 发送订阅信息到后端
      const token = localStorage.getItem('token');
      if (token) {
        const response = await fetch('/api/push/subscribe', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
          },
          body: JSON.stringify(subscription)
        });
        
        if (response.ok) {
          console.log('推送订阅成功');
        } else {
          console.log('推送订阅失败:', await response.json());
        }
      }
    } else {
      console.log('通知权限被拒绝');
    }
  } catch (error) {
    console.error('推送通知设置失败:', error);
  }
}

// 辅助函数：将base64字符串转换为Uint8Array
function urlBase64ToUint8Array(base64String: string) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding)
    .replace(/-/g, '+')
    .replace(/_/g, '/');
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}
