<template>
  <el-container class="main-container">
    <el-aside :width="isCollapse ? '64px' : '220px'" class="sidebar">
      <div class="logo">
        <el-icon v-if="isCollapse" :size="28"><OfficeBuilding /></el-icon>
        <span v-else class="logo-text">联合办公运营平台</span>
      </div>
      <el-menu
        :default-active="activeMenu"
        :collapse="isCollapse"
        :router="true"
        background-color="#304156"
        text-color="#bfcbd9"
        active-text-color="#409eff"
      >
        <el-menu-item index="/dashboard">
          <el-icon><Odometer /></el-icon>
          <template #title>仪表盘</template>
        </el-menu-item>
        
        <el-sub-menu index="tenants" v-if="userStore.isSuperUser">
          <template #title>
            <el-icon><OfficeBuilding /></el-icon>
            <span>租户管理</span>
          </template>
          <el-menu-item index="/tenants">租户列表</el-menu-item>
        </el-sub-menu>
        
        <el-menu-item index="/sites">
          <el-icon><Location /></el-icon>
          <template #title>站点管理</template>
        </el-menu-item>
        
        <el-sub-menu index="spaces">
          <template #title>
            <el-icon><Grid /></el-icon>
            <span>空间管理</span>
          </template>
          <el-menu-item index="/spaces">空间列表</el-menu-item>
          <el-menu-item index="/spaces/types">空间类型</el-menu-item>
          <el-menu-item index="/spaces/maintenances">维护管理</el-menu-item>
        </el-sub-menu>
        
        <el-sub-menu index="bookings">
          <template #title>
            <el-icon><Calendar /></el-icon>
            <span>预订管理</span>
          </template>
          <el-menu-item index="/bookings">预订列表</el-menu-item>
          <el-menu-item index="/bookings/calendar">日历视图</el-menu-item>
          <el-menu-item index="/bookings/create">创建预订</el-menu-item>
        </el-sub-menu>
        
        <el-sub-menu index="customers">
          <template #title>
            <el-icon><User /></el-icon>
            <span>客户管理</span>
          </template>
          <el-menu-item index="/customers">客户列表</el-menu-item>
          <el-menu-item index="/customers/profiles">客户画像</el-menu-item>
          <el-menu-item index="/customers/predictions">续约预测</el-menu-item>
        </el-sub-menu>
        
        <el-sub-menu index="billing">
          <template #title>
            <el-icon><Money /></el-icon>
            <span>计费管理</span>
          </template>
          <el-menu-item index="/billing">账单列表</el-menu-item>
          <el-menu-item index="/billing/invoices">发票管理</el-menu-item>
          <el-menu-item index="/billing/utilities">水电分摊</el-menu-item>
        </el-sub-menu>
        
        <el-menu-item index="/recommendations">
          <el-icon><MagicStick /></el-icon>
          <template #title>智能推荐</template>
        </el-menu-item>
        
        <el-menu-item index="/reports">
          <el-icon><DataAnalysis /></el-icon>
          <template #title>报表分析</template>
        </el-menu-item>
        
        <el-sub-menu index="system">
          <template #title>
            <el-icon><Setting /></el-icon>
            <span>系统设置</span>
          </template>
          <el-menu-item index="/system/users">用户管理</el-menu-item>
          <el-menu-item index="/system/roles">角色管理</el-menu-item>
          <el-menu-item index="/system/permissions">权限管理</el-menu-item>
        </el-sub-menu>
      </el-menu>
    </el-aside>
    
    <el-container>
      <el-header class="header">
        <div class="header-left">
          <el-icon class="collapse-btn" @click="toggleCollapse">
            <Fold v-if="!isCollapse" />
            <Expand v-else />
          </el-icon>
          <el-breadcrumb separator="/">
            <el-breadcrumb-item v-for="item in breadcrumbs" :key="item.path">
              {{ item.meta?.title || item.name }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        
        <div class="header-right">
          <el-dropdown @command="handleCommand">
            <span class="user-info">
              <el-avatar :size="32" :src="userStore.userInfo?.avatar">
                <el-icon><User /></el-icon>
              </el-avatar>
              <span class="username">{{ userStore.userInfo?.first_name || userStore.userInfo?.username }}</span>
              <el-icon><ArrowDown /></el-icon>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">
                  <el-icon><User /></el-icon>
                  个人中心
                </el-dropdown-item>
                <el-dropdown-item command="settings">
                  <el-icon><Setting /></el-icon>
                  系统设置
                </el-dropdown-item>
                <el-dropdown-item divided command="logout">
                  <el-icon><SwitchButton /></el-icon>
                  退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>
      
      <el-main class="main-content">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { ElMessageBox } from 'element-plus'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const isCollapse = ref(false)

const activeMenu = computed(() => route.path)

const breadcrumbs = computed(() => {
  return route.matched.filter(item => item.meta?.title)
})

function toggleCollapse() {
  isCollapse.value = !isCollapse.value
}

function handleCommand(command) {
  switch (command) {
    case 'profile':
      router.push('/system/users')
      break
    case 'settings':
      router.push('/system')
      break
    case 'logout':
      ElMessageBox.confirm('确定要退出登录吗？', '提示', {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }).then(() => {
        userStore.handleLogout()
      }).catch(() => {})
      break
  }
}
</script>

<style lang="scss" scoped>
.main-container {
  height: 100vh;
}

.sidebar {
  background-color: #304156;
  transition: width 0.3s;
  overflow: hidden;

  .logo {
    height: 60px;
    display: flex;
    align-items: center;
    justify-content: center;
    background-color: #263445;
    color: #fff;
    font-size: 16px;
    font-weight: bold;

    .logo-text {
      margin-left: 10px;
    }
  }

  :deep(.el-menu) {
    border-right: none;
  }
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background-color: #fff;
  box-shadow: 0 1px 4px rgba(0, 21, 41, 0.08);
  padding: 0 20px;

  .header-left {
    display: flex;
    align-items: center;

    .collapse-btn {
      font-size: 20px;
      cursor: pointer;
      margin-right: 15px;
      color: #5a5e66;

      &:hover {
        color: #409eff;
      }
    }
  }

  .header-right {
    .user-info {
      display: flex;
      align-items: center;
      cursor: pointer;
      color: #5a5e66;

      .username {
        margin: 0 8px;
      }
    }
  }
}

.main-content {
  background-color: #f5f7fa;
  padding: 20px;
  overflow-y: auto;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
