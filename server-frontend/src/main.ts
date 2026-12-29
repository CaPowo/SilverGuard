import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { registerHttpBridge } from './api/http'
import { useAuthStore } from './stores/auth'
import { useRealtimeStore } from './stores/realtime'
import { useToastStore } from './stores/toast'
import './style.css'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)

const authStore = useAuthStore(pinia)
const toastStore = useToastStore(pinia)
const realtimeStore = useRealtimeStore(pinia)

registerHttpBridge({
  onTokensRefreshed: (tokenData) => {
    authStore.applyTokens(tokenData)
  },
  onSessionExpired: () => {
    realtimeStore.disconnect()
    authStore.clearSession()
    if (router.currentRoute.value.path !== '/login') {
      router.replace('/login')
    }
  },
  onErrorToast: (title, message) => {
    toastStore.error(title, message)
  },
})

app.mount('#app')
