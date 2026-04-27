import request from './index'

export function getTenants(params) {
  return request({
    url: '/tenants/tenants/',
    method: 'get',
    params
  })
}

export function getTenant(id) {
  return request({
    url: `/tenants/tenants/${id}/`,
    method: 'get'
  })
}

export function createTenant(data) {
  return request({
    url: '/tenants/tenants/',
    method: 'post',
    data
  })
}

export function updateTenant(id, data) {
  return request({
    url: `/tenants/tenants/${id}/`,
    method: 'put',
    data
  })
}

export function deleteTenant(id) {
  return request({
    url: `/tenants/tenants/${id}/`,
    method: 'delete'
  })
}

export function getTenantConfig(id) {
  return request({
    url: `/tenants/tenants/${id}/config/`,
    method: 'get'
  })
}

export function updateTenantConfig(id, data) {
  return request({
    url: `/tenants/tenants/${id}/config/`,
    method: 'put',
    data
  })
}

export function getTenantStats(id) {
  return request({
    url: `/tenants/tenants/${id}/stats/`,
    method: 'get'
  })
}

export function getSites(params) {
  return request({
    url: '/tenants/sites/',
    method: 'get',
    params
  })
}

export function getSite(id) {
  return request({
    url: `/tenants/sites/${id}/`,
    method: 'get'
  })
}

export function createSite(data) {
  return request({
    url: '/tenants/sites/',
    method: 'post',
    data
  })
}

export function updateSite(id, data) {
  return request({
    url: `/tenants/sites/${id}/`,
    method: 'put',
    data
  })
}

export function deleteSite(id) {
  return request({
    url: `/tenants/sites/${id}/`,
    method: 'delete'
  })
}

export function getSiteSpaces(id) {
  return request({
    url: `/tenants/sites/${id}/spaces/`,
    method: 'get'
  })
}

export function getSiteAvailability(id, params) {
  return request({
    url: `/tenants/sites/${id}/availability/`,
    method: 'get',
    params
  })
}
