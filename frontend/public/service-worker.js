// 缓存名称
const CACHE_NAME = 'txquant-pwa-v1';

// 需要缓存的资源
const STATIC_ASSETS = [
  '/',
  '/index.html',
  '/manifest.json',
  '/favicon.ico',
  '/favicon.png',
  '/favicon.svg',
  '/assets/index.js',
  '/assets/index.css'
];

// 检测是否为 iOS Safari
const isIOS = () => {
  return navigator.userAgent.match(/(iPad|iPhone|iPod)/g);
};

// 安装事件 - 缓存静态资源
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => {
        console.log('Opened cache');
        // iOS Safari 可能对缓存大小有限制，只缓存必要资源
        return cache.addAll(STATIC_ASSETS);
      })
      .then(() => self.skipWaiting())
      .catch((error) => {
        console.error('Cache installation failed:', error);
        // 即使缓存失败，也继续安装
        self.skipWaiting();
      })
  );
});

// 激活事件 - 清理旧缓存
self.addEventListener('activate', (event) => {
  const cacheWhitelist = [CACHE_NAME];
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames.map((cacheName) => {
          if (cacheWhitelist.indexOf(cacheName) === -1) {
            return caches.delete(cacheName);
          }
        })
      );
    })
    .then(() => self.clients.claim())
    .catch((error) => {
      console.error('Cache cleanup failed:', error);
      // 即使清理失败，也继续激活
      self.clients.claim();
    })
  );
});

// fetch事件 - 处理网络请求
self.addEventListener('fetch', (event) => {
  // 只处理 GET 请求，跳过 POST/PUT/DELETE 等请求
  if (event.request.method !== 'GET') {
    return fetch(event.request);
  }
  
  // 跳过 API 请求，不缓存
  if (event.request.url.includes('/api/') || event.request.url.includes('/ws')) {
    return fetch(event.request);
  }

  event.respondWith(
    caches.match(event.request)
      .then((response) => {
        // 如果缓存中有响应，则返回缓存
        if (response) {
          return response;
        }

        // 否则发起网络请求
        return fetch(event.request)
          .then((response) => {
            // 检查响应是否有效
            if (!response || response.status !== 200 || response.type !== 'basic') {
              return response;
            }

            // 克隆响应，因为响应流只能使用一次
            const responseToCache = response.clone();

            // 只缓存 HTTP/HTTPS 请求，避免 chrome-extension 等协议的错误
            const url = new URL(event.request.url);
            if (url.protocol === 'http:' || url.protocol === 'https:') {
              caches.open(CACHE_NAME)
                .then((cache) => {
                  cache.put(event.request, responseToCache);
                })
                .catch((error) => {
                  console.error('Cache put failed:', error);
                });
            }

            return response;
          })
          .catch(() => {
            // 网络请求失败时的 fallback
            if (event.request.mode === 'navigate') {
              return caches.match('/index.html');
            }
          });
      })
  );
});

// 后台同步事件 - 用于离线操作
self.addEventListener('sync', (event) => {
  if (event.tag === 'sync-data') {
    event.waitUntil(syncData());
  }
});

// 后台同步函数
async function syncData() {
  try {
    // 这里可以实现离线数据同步逻辑
    console.log('Syncing data...');
    // 例如：同步本地存储的交易请求到服务器
  } catch (error) {
    console.error('Sync failed:', error);
  }
}

// 推送通知事件
self.addEventListener('push', (event) => {
  try {
    // 处理推送数据
    let data;
    try {
      // 首先检查是否有数据
      if (!event.data) {
        data = { title: '天行量化', body: '您有新的消息' };
      } else {
        // 尝试解析为JSON
        try {
          data = event.data.json();
        } catch (e) {
          // 如果不是 JSON 格式，使用默认数据
          data = { title: '天行量化', body: '您有新的消息' };
        }
      }
    } catch (e) {
      // 如果不是 JSON 格式，使用默认数据
      data = { title: '天行量化', body: '您有新的消息' };
    }
    
    // 支持两种数据格式
    // 1. 直接格式: { title, body, url }
    // 2. 嵌套格式: { notification: { title, body, data: { url } } }
    const title = data.title || data.notification?.title || '天行量化';
    const body = data.body || data.notification?.body || '您有新的消息';
    const url = data.url || data.notification?.data?.url || '/';
    
    // Android 和 iOS Safari 通用配置
    const options = {
      body: body,
      icon: '/favicon.png',
      badge: '/favicon.png',
      data: {
        url: url
      },
      // iOS Safari 需要 requireInteraction 来保持通知显示
      requireInteraction: false,
      // Android 支持震动模式
      vibrate: [200, 100, 200],
      // 声音设置
      sound: 'default'
    };

    event.waitUntil(
      self.registration.showNotification(title, options)
        .catch((error) => {
          console.error('Notification display failed:', error);
        })
    );
  } catch (error) {
    console.error('推送通知处理失败:', error);
    // 如果解析失败，显示默认通知
    event.waitUntil(
      self.registration.showNotification('天行量化', {
        body: '您有新的消息',
        icon: '/favicon.ico',
        badge: '/favicon.ico'
      })
      .catch((error) => {
        console.error('Default notification display failed:', error);
      })
    );
  }
});

// 通知点击事件
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  
  const url = event.notification.data?.url || '/';
  
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then((clientList) => {
        // 如果应用已经打开，聚焦到该窗口并导航
        for (const client of clientList) {
          if (client.url && 'focus' in client) {
            client.focus();
            // 发送消息给客户端，让客户端进行路由跳转
            client.postMessage({
              type: 'notification-click',
              url: url
            });
            return;
          }
        }
        // 如果应用未打开，打开新窗口
        if (clients.openWindow) {
          return clients.openWindow(url)
            .catch((error) => {
              console.error('Window opening failed:', error);
            });
        }
      })
      .catch((error) => {
        console.error('Notification click handling failed:', error);
      })
  );
});

// 后台消息事件 - 用于接收后台消息
self.addEventListener('message', (event) => {
  console.log('Received message:', event.data);
  // 处理来自客户端的消息
});

// 错误处理
self.addEventListener('error', (event) => {
  console.error('Service Worker error:', event.error);
});

self.addEventListener('unhandledrejection', (event) => {
  console.error('Unhandled promise rejection:', event.reason);
});