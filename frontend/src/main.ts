import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import './styles/variables.css'
import './styles/global.css'
import './styles/design-tokens.css'
import './styles/vant-overlay-blur.css'
import { getVapidPublicKey, subscribePush } from './api/user'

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

// 检测iOS版本
function getiOSVersion() {
  const match = navigator.userAgent.match(/iPhone OS (\d+)_(\d+)/i);
  if (match) {
    return parseInt(match[1], 10);
  }
  return null;
}

// 检测是否是iOS设备
function isiOS() {
  return /iPad|iPhone|iPod/.test(navigator.userAgent) && !window.MSStream;
}

// 检测是否是Safari浏览器 (iOS 唯一支持 PWA 的环境)
function isSafari() {
  return /^((?!chrome|android|CriOS|FxiOS|EdgiOS).)*safari/i.test(navigator.userAgent);
}

// 检测是否已添加到主屏幕
function isStandalone() {
  return window.matchMedia('(display-mode: standalone)').matches || (window.navigator as any).standalone;
}

// 注册Service Worker
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/service-worker.js')
      .then((registration) => {
        console.log('Service Worker 注册成功:', registration.scope);
        // 检查是否已登录，如果已登录则请求推送通知权限
        const token = localStorage.getItem('token');
        if (token) {
          // 异步请求通知权限，避免阻塞主线程
          requestNotificationPermission(registration).catch((error) => {
            console.error('请求通知权限失败:', error);
            // 权限请求失败不影响应用正常运行
          });
        }
      })
      .catch((error) => {
        console.log('Service Worker 注册失败:', error);
        // Service Worker注册失败不影响应用正常运行
      });
  });
} else {
  console.log('当前浏览器不支持Service Worker');
  // 浏览器不支持Service Worker，应用仍可正常运行
}

// 添加全局错误处理
window.addEventListener('error', (event) => {
  console.error('全局错误:', event.error);
  // 可以发送错误报告到后端
});

window.addEventListener('unhandledrejection', (event) => {
  console.error('未处理的Promise拒绝:', event.reason);
  // 可以发送错误报告到后端
});

// 请求通知权限并订阅推送
async function requestNotificationPermission(registration: ServiceWorkerRegistration) {
  try {
    // 检查是否支持推送通知
    if (!('Notification' in window)) {
      console.log('当前浏览器不支持通知');
      return;
    }
    
    // 检查是否支持推送Manager
    if (!registration.pushManager) {
      console.log('当前浏览器不支持推送通知');
      return;
    }
    
    // 检查iOS版本，iOS 16.4+ 才支持Web Push API
    const iOSVersion = getiOSVersion();
    if (isiOS() && iOSVersion && iOSVersion < 16) {
      console.log('iOS版本低于16.4，不支持Web Push API');
      return;
    }
    
    // 请求通知权限
    const permission = await Notification.requestPermission();
    if (permission === 'granted') {
      console.log('通知权限已授予');
      
      // 从后端获取VAPID公钥
      try {
        const vapidResponse = await getVapidPublicKey();
        // 适配新的 ApiResponse 格式
        const data = vapidResponse.data;
        const publicKey = data?.code === 0 ? data.data?.publicKey : (data as any)?.publicKey;
        
        if (!publicKey) {
          console.log('获取VAPID公钥失败');
          return;
        }
        
        // 获取推送订阅
        try {
          const subscription = await registration.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: urlBase64ToUint8Array(publicKey)
          });
          
          // 发送订阅信息到后端
          try {
            const response = await subscribePush(subscription);
            
            // 适配新的 ApiResponse 格式
            const resData = response.data;
            if (resData?.code === 0 || (resData as any)?.status === 'success') {
              console.log('推送订阅成功');
            } else {
              console.log('推送订阅失败:', resData?.msg || (resData as any)?.message);
            }
          } catch (error) {
            console.error('发送订阅信息失败:', error);
          }
        } catch (error) {
          console.error('获取推送订阅失败:', error);
          // 检查是否是iOS特定错误
          if (isiOS()) {
            console.log('iOS推送订阅失败，可能需要更新到iOS 16.4+');
          }
        }
      } catch (error) {
        console.error('获取VAPID公钥失败:', error);
      }
    } else if (permission === 'denied') {
      console.log('通知权限被拒绝');
      // 可以提示用户在浏览器设置中允许通知
    } else {
      console.log('通知权限未决定');
      // 可以在适当的时机再次请求权限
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
