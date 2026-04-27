import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '@/stores/user'

const request = axios.create({
  baseURL: '/api',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
})

request.interceptors.request.use(
  (config) => {
    const userStore = useUserStore()
    if (userStore.token) {
      config.headers.Authorization = `Bearer ${userStore.token}`
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

request.interceptors.response.use(
  (response) => {
    return response.data
  },
  async (error) => {
    const userStore = useUserStore()
    const originalRequest = error.config

    if (error.response) {
      switch (error.response.status) {
        case 400:
          ElMessage.error(error.response.data?.detail || '请求参数错误')
          break
        case 401:
          if (!originalRequest._retry && userStore.refreshToken) {
            originalRequest._retry = true
            try {
              await userStore.handleRefreshToken()
              return request(originalRequest)
            } catch (refreshError) {
              ElMessage.error('登录已过期，请重新登录')
              userStore.clearAuth()
              window.location.href = '/login'
              return Promise.reject(refreshError)
            }
          } else {
            ElMessage.error('未授权，请登录')
            userStore.clearAuth()
            window.location.href = '/login'
          }
          break
        case 403:
          ElMessage.error('没有权限访问此资源')
          break
        case 404:
          ElMessage.error('请求的资源不存在')
          break
        case 500:
          ElMessage.error('服务器内部错误')
          break
        default:
          ElMessage.error(error.response.data?.detail || `请求失败: ${error.response.status}`)
      }
    } else {
      ElMessage.error('网络错误，请检查网络连接')
    }

    return Promise.reject(error)
  }
)

export default request
