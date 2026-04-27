import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { login, logout, getCurrentUser, refreshToken } from '@/api/auth'
import router from '@/router'

export const useUserStore = defineStore('user', () => {
  const token = ref(localStorage.getItem('token') || '')
  const refreshToken_ = ref(localStorage.getItem('refreshToken') || '')
  const userInfo = ref(JSON.parse(localStorage.getItem('userInfo') || 'null'))
  const permissions = ref(JSON.parse(localStorage.getItem('permissions') || '[]'))

  const isAuthenticated = computed(() => !!token.value)
  const isSuperUser = computed(() => userInfo.value?.is_superuser || false)
  const isTenantAdmin = computed(() => userInfo.value?.is_tenant_admin || false)
  const roles = computed(() => {
    if (isSuperUser.value) return ['superuser']
    if (isTenantAdmin.value) return ['tenant_admin']
    return userInfo.value?.roles?.map(r => r.code) || []
  })
  const tenant = computed(() => userInfo.value?.tenant || null)

  function setToken(newToken, newRefreshToken) {
    token.value = newToken
    refreshToken_.value = newRefreshToken
    localStorage.setItem('token', newToken)
    localStorage.setItem('refreshToken', newRefreshToken)
  }

  function setUserInfo(info) {
    userInfo.value = info
    localStorage.setItem('userInfo', JSON.stringify(info))
    if (info?.permissions) {
      permissions.value = info.permissions
      localStorage.setItem('permissions', JSON.stringify(info.permissions))
    }
  }

  function clearAuth() {
    token.value = ''
    refreshToken_.value = ''
    userInfo.value = null
    permissions.value = []
    localStorage.removeItem('token')
    localStorage.removeItem('refreshToken')
    localStorage.removeItem('userInfo')
    localStorage.removeItem('permissions')
  }

  async function handleLogin(credentials) {
    try {
      const response = await login(credentials)
      setToken(response.access, response.refresh)
      setUserInfo(response.user)
      return response
    } catch (error) {
      throw error
    }
  }

  async function handleLogout() {
    try {
      await logout(refreshToken_.value)
    } catch (error) {
      console.error('Logout error:', error)
    } finally {
      clearAuth()
      router.push({ name: 'Login' })
    }
  }

  async function fetchCurrentUser() {
    try {
      const response = await getCurrentUser()
      setUserInfo(response)
      return response
    } catch (error) {
      clearAuth()
      router.push({ name: 'Login' })
      throw error
    }
  }

  async function handleRefreshToken() {
    try {
      const response = await refreshToken(refreshToken_.value)
      setToken(response.access, response.refresh || refreshToken_.value)
      return response
    } catch (error) {
      clearAuth()
      router.push({ name: 'Login' })
      throw error
    }
  }

  function hasPermission(permissionCode) {
    if (isSuperUser.value) return true
    return permissions.value.includes(permissionCode)
  }

  return {
    token,
    refreshToken: refreshToken_,
    userInfo,
    permissions,
    isAuthenticated,
    isSuperUser,
    isTenantAdmin,
    roles,
    tenant,
    setToken,
    setUserInfo,
    clearAuth,
    handleLogin,
    handleLogout,
    fetchCurrentUser,
    handleRefreshToken,
    hasPermission
  }
})
