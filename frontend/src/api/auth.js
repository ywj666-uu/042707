import request from './index'

export function login(data) {
  return request({
    url: '/auth/login/',
    method: 'post',
    data
  })
}

export function register(data) {
  return request({
    url: '/auth/register/',
    method: 'post',
    data
  })
}

export function logout(refreshToken) {
  return request({
    url: '/auth/logout/',
    method: 'post',
    data: { refresh: refreshToken }
  })
}

export function refreshToken(refreshToken) {
  return request({
    url: '/auth/refresh_token/',
    method: 'post',
    data: { refresh: refreshToken }
  })
}

export function getCurrentUser() {
  return request({
    url: '/users/me/',
    method: 'get'
  })
}

export function updateProfile(data) {
  return request({
    url: '/users/update_profile/',
    method: 'put',
    data
  })
}

export function changePassword(data) {
  return request({
    url: '/users/change_password/',
    method: 'post',
    data
  })
}
