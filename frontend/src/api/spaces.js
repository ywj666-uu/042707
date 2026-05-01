import request from './index'

export function getSpaces(params) {
  return request({
    url: '/spaces/spaces/',
    method: 'get',
    params
  })
}

export function getSpace(id) {
  return request({
    url: `/spaces/spaces/${id}/`,
    method: 'get'
  })
}

export function createSpace(data) {
  return request({
    url: '/spaces/spaces/',
    method: 'post',
    data
  })
}

export function updateSpace(id, data) {
  return request({
    url: `/spaces/spaces/${id}/`,
    method: 'put',
    data
  })
}

export function deleteSpace(id) {
  return request({
    url: `/spaces/spaces/${id}/`,
    method: 'delete'
  })
}

export function checkSpaceAvailability(id, data) {
  return request({
    url: `/spaces/spaces/${id}/check_availability/`,
    method: 'post',
    data
  })
}

export function getSpaceAvailabilityByDate(id, params) {
  return request({
    url: `/spaces/spaces/${id}/availability_by_date/`,
    method: 'get',
    params
  })
}

export function getAvailableSpaces(params) {
  return request({
    url: '/spaces/spaces/available_spaces/',
    method: 'get',
    params
  })
}

export function getSpaceUpcomingBookings(id) {
  return request({
    url: `/spaces/spaces/${id}/upcoming_bookings/`,
    method: 'get'
  })
}

export function getSpaceMaintenanceHistory(id) {
  return request({
    url: `/spaces/spaces/${id}/maintenance_history/`,
    method: 'get'
  })
}

export function getSpaceTypes(params) {
  return request({
    url: '/spaces/space-types/',
    method: 'get',
    params
  })
}

export function createSpaceType(data) {
  return request({
    url: '/spaces/space-types/',
    method: 'post',
    data
  })
}

export function updateSpaceType(id, data) {
  return request({
    url: `/spaces/space-types/${id}/`,
    method: 'put',
    data
  })
}

export function deleteSpaceType(id) {
  return request({
    url: `/spaces/space-types/${id}/`,
    method: 'delete'
  })
}

export function getAmenities(params) {
  return request({
    url: '/spaces/amenities/',
    method: 'get',
    params
  })
}

export function createAmenity(data) {
  return request({
    url: '/spaces/amenities/',
    method: 'post',
    data
  })
}

export function updateAmenity(id, data) {
  return request({
    url: `/spaces/amenities/${id}/`,
    method: 'put',
    data
  })
}

export function deleteAmenity(id) {
  return request({
    url: `/spaces/amenities/${id}/`,
    method: 'delete'
  })
}

export function getMaintenances(params) {
  return request({
    url: '/spaces/maintenances/',
    method: 'get',
    params
  })
}

export function getMaintenance(id) {
  return request({
    url: `/spaces/maintenances/${id}/`,
    method: 'get'
  })
}

export function createMaintenance(data) {
  return request({
    url: '/spaces/maintenances/',
    method: 'post',
    data
  })
}

export function updateMaintenance(id, data) {
  return request({
    url: `/spaces/maintenances/${id}/`,
    method: 'put',
    data
  })
}

export function deleteMaintenance(id) {
  return request({
    url: `/spaces/maintenances/${id}/`,
    method: 'delete'
  })
}

export function startMaintenance(id) {
  return request({
    url: `/spaces/maintenances/${id}/start/`,
    method: 'post'
  })
}

export function completeMaintenance(id) {
  return request({
    url: `/spaces/maintenances/${id}/complete/`,
    method: 'post'
  })
}

export function cancelMaintenance(id) {
  return request({
    url: `/spaces/maintenances/${id}/cancel/`,
    method: 'post'
  })
}
