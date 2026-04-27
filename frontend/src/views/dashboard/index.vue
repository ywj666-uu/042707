<template>
  <div class="dashboard-container">
    <el-row :gutter="20" class="mb-20">
      <el-col :span="6">
        <el-card class="stat-card" shadow="hover">
          <div class="stat-content">
            <div class="stat-info">
              <div class="stat-value">{{ stats.totalSpaces }}</div>
              <div class="stat-label">空间总数</div>
            </div>
            <div class="stat-icon" style="background: linear-gradient(135deg, #409eff, #66b1ff)">
              <el-icon :size="32"><Grid /></el-icon>
            </div>
          </div>
          <div class="stat-footer">
            <span class="increase" v-if="stats.spacesGrowth > 0">
              <el-icon><ArrowUp /></el-icon> {{ stats.spacesGrowth }}%
            </span>
            <span class="decrease" v-else-if="stats.spacesGrowth < 0">
              <el-icon><ArrowDown /></el-icon> {{ Math.abs(stats.spacesGrowth) }}%
            </span>
            <span class="text">较上月</span>
          </div>
        </el-card>
      </el-col>

      <el-col :span="6">
        <el-card class="stat-card" shadow="hover">
          <div class="stat-content">
            <div class="stat-info">
              <div class="stat-value">{{ stats.totalBookings }}</div>
              <div class="stat-label">本月预订</div>
            </div>
            <div class="stat-icon" style="background: linear-gradient(135deg, #67c23a, #85ce61)">
              <el-icon :size="32"><Calendar /></el-icon>
            </div>
          </div>
          <div class="stat-footer">
            <span class="increase" v-if="stats.bookingsGrowth > 0">
              <el-icon><ArrowUp /></el-icon> {{ stats.bookingsGrowth }}%
            </span>
            <span class="decrease" v-else-if="stats.bookingsGrowth < 0">
              <el-icon><ArrowDown /></el-icon> {{ Math.abs(stats.bookingsGrowth) }}%
            </span>
            <span class="text">较上月</span>
          </div>
        </el-card>
      </el-col>

      <el-col :span="6">
        <el-card class="stat-card" shadow="hover">
          <div class="stat-content">
            <div class="stat-info">
              <div class="stat-value">¥{{ stats.totalRevenue }}</div>
              <div class="stat-label">本月收入</div>
            </div>
            <div class="stat-icon" style="background: linear-gradient(135deg, #e6a23c, #ebb563)">
              <el-icon :size="32"><Money /></el-icon>
            </div>
          </div>
          <div class="stat-footer">
            <span class="increase" v-if="stats.revenueGrowth > 0">
              <el-icon><ArrowUp /></el-icon> {{ stats.revenueGrowth }}%
            </span>
            <span class="decrease" v-else-if="stats.revenueGrowth < 0">
              <el-icon><ArrowDown /></el-icon> {{ Math.abs(stats.revenueGrowth) }}%
            </span>
            <span class="text">较上月</span>
          </div>
        </el-card>
      </el-col>

      <el-col :span="6">
        <el-card class="stat-card" shadow="hover">
          <div class="stat-content">
            <div class="stat-info">
              <div class="stat-value">{{ stats.totalCustomers }}</div>
              <div class="stat-label">客户总数</div>
            </div>
            <div class="stat-icon" style="background: linear-gradient(135deg, #f56c6c, #f78989)">
              <el-icon :size="32"><User /></el-icon>
            </div>
          </div>
          <div class="stat-footer">
            <span class="increase" v-if="stats.customersGrowth > 0">
              <el-icon><ArrowUp /></el-icon> {{ stats.customersGrowth }}%
            </span>
            <span class="decrease" v-else-if="stats.customersGrowth < 0">
              <el-icon><ArrowDown /></el-icon> {{ Math.abs(stats.customersGrowth) }}%
            </span>
            <span class="text">较上月</span>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20">
      <el-col :span="16">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">
              <span>收入趋势</span>
              <el-radio-group v-model="revenueChartType" size="small">
                <el-radio-button label="month">本月</el-radio-button>
                <el-radio-button label="quarter">本季度</el-radio-button>
                <el-radio-button label="year">本年</el-radio-button>
              </el-radio-group>
            </div>
          </template>
          <div ref="revenueChartRef" class="chart-container"></div>
        </el-card>
      </el-col>

      <el-col :span="8">
        <el-card class="chart-card">
          <template #header>
            <span>空间类型分布</span>
          </template>
          <div ref="spaceTypeChartRef" class="chart-container"></div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20" class="mt-20">
      <el-col :span="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">
              <span>即将到期预订</span>
              <el-link type="primary" :underline="false">查看全部</el-link>
            </div>
          </template>
          <el-table :data="upcomingBookings" style="width: 100%">
            <el-table-column prop="booking_number" label="预订编号" width="140" />
            <el-table-column prop="space_name" label="空间" />
            <el-table-column prop="customer_name" label="客户" />
            <el-table-column prop="end_time" label="到期时间" width="180">
              <template #default="{ row }">
                <el-tag type="warning" size="small">
                  {{ formatDateTime(row.end_time) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100">
              <template #default>
                <el-link type="primary" :underline="false">详情</el-link>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card class="chart-card">
          <template #header>
            <div class="card-header">
              <span>续约流失预警</span>
              <el-link type="primary" :underline="false">查看全部</el-link>
            </div>
          </template>
          <el-table :data="churnPredictions" style="width: 100%">
            <el-table-column prop="customer_name" label="客户" />
            <el-table-column prop="contract_end" label="合同到期" width="140" />
            <el-table-column prop="churn_probability" label="流失概率" width="120">
              <template #default="{ row }">
                <el-progress
                  :percentage="row.churn_probability"
                  :color="row.churn_probability > 60 ? '#f56c6c' : row.churn_probability > 30 ? '#e6a23c' : '#67c23a'"
                  :stroke-width="10"
                />
              </template>
            </el-table-column>
            <el-table-column label="风险等级" width="100">
              <template #default="{ row }">
                <el-tag :type="getRiskType(row.churn_probability)" size="small">
                  {{ getRiskLevel(row.churn_probability) }}
                </el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, nextTick, watch } from 'vue'
import * as echarts from 'echarts'
import dayjs from 'dayjs'

const revenueChartRef = ref(null)
const spaceTypeChartRef = ref(null)
let revenueChart = null
let spaceTypeChart = null

const revenueChartType = ref('month')

const stats = reactive({
  totalSpaces: 156,
  totalBookings: 892,
  totalRevenue: '456,800',
  totalCustomers: 328,
  spacesGrowth: 12.5,
  bookingsGrowth: 8.3,
  revenueGrowth: 15.2,
  customersGrowth: 5.8
})

const upcomingBookings = ref([
  { id: 1, booking_number: 'BK202401150001', space_name: 'A区工位-12', customer_name: '科技有限公司', end_time: '2024-01-20 18:00:00' },
  { id: 2, booking_number: 'BK202401140003', space_name: '会议室B-302', customer_name: '创新工作室', end_time: '2024-01-21 17:00:00' },
  { id: 3, booking_number: 'BK202401130002', space_name: '独立办公室C', customer_name: '云端科技', end_time: '2024-01-22 12:00:00' },
  { id: 4, booking_number: 'BK202401120005', space_name: 'A区工位-28', customer_name: '数据智能', end_time: '2024-01-23 18:00:00' }
])

const churnPredictions = ref([
  { id: 1, customer_name: '创新科技有限公司', contract_end: '2024-02-15', churn_probability: 75 },
  { id: 2, customer_name: '云端数据服务', contract_end: '2024-02-20', churn_probability: 45 },
  { id: 3, customer_name: '智慧办公系统', contract_end: '2024-02-25', churn_probability: 20 },
  { id: 4, customer_name: '未来科技工作室', contract_end: '2024-03-01', churn_probability: 85 }
])

function formatDateTime(dateStr) {
  return dayjs(dateStr).format('MM-DD HH:mm')
}

function getRiskType(probability) {
  if (probability > 60) return 'danger'
  if (probability > 30) return 'warning'
  return 'success'
}

function getRiskLevel(probability) {
  if (probability > 60) return '高风险'
  if (probability > 30) return '中风险'
  return '低风险'
}

function initRevenueChart() {
  if (!revenueChartRef.value) return
  
  revenueChart = echarts.init(revenueChartRef.value)
  
  const option = {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#e4e7ed',
      borderWidth: 1,
      textStyle: {
        color: '#303133'
      }
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '3%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月'],
      axisLine: {
        lineStyle: {
          color: '#dcdfe6'
        }
      },
      axisLabel: {
        color: '#606266'
      }
    },
    yAxis: {
      type: 'value',
      axisLine: {
        show: false
      },
      axisTick: {
        show: false
      },
      splitLine: {
        lineStyle: {
          color: '#f4f4f5'
        }
      },
      axisLabel: {
        color: '#606266',
        formatter: '{value}k'
      }
    },
    series: [
      {
        name: '收入',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: {
          width: 3,
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 1,
            y2: 0,
            colorStops: [
              { offset: 0, color: '#409eff' },
              { offset: 1, color: '#66b1ff' }
            ]
          }
        },
        itemStyle: {
          color: '#409eff',
          borderColor: '#fff',
          borderWidth: 2
        },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(64, 158, 255, 0.3)' },
              { offset: 1, color: 'rgba(64, 158, 255, 0.05)' }
            ]
          }
        },
        data: [120, 132, 101, 134, 90, 230, 210, 182, 191, 234, 290, 330]
      }
    ]
  }
  
  revenueChart.setOption(option)
}

function initSpaceTypeChart() {
  if (!spaceTypeChartRef.value) return
  
  spaceTypeChart = echarts.init(spaceTypeChartRef.value)
  
  const option = {
    tooltip: {
      trigger: 'item',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#e4e7ed',
      borderWidth: 1,
      textStyle: {
        color: '#303133'
      }
    },
    legend: {
      orient: 'vertical',
      right: '5%',
      top: 'center',
      itemWidth: 10,
      itemHeight: 10,
      textStyle: {
        color: '#606266'
      }
    },
    series: [
      {
        name: '空间类型',
        type: 'pie',
        radius: ['45%', '70%'],
        center: ['35%', '50%'],
        avoidLabelOverlap: false,
        itemStyle: {
          borderRadius: 8,
          borderColor: '#fff',
          borderWidth: 2
        },
        label: {
          show: false,
          position: 'center'
        },
        emphasis: {
          label: {
            show: true,
            fontSize: 16,
            fontWeight: 'bold'
          }
        },
        labelLine: {
          show: false
        },
        data: [
          { value: 86, name: '工位', itemStyle: { color: '#409eff' } },
          { value: 24, name: '会议室', itemStyle: { color: '#67c23a' } },
          { value: 28, name: '独立办公室', itemStyle: { color: '#e6a23c' } },
          { value: 12, name: '活动空间', itemStyle: { color: '#f56c6c' } },
          { value: 6, name: '电话亭', itemStyle: { color: '#909399' } }
        ]
      }
    ]
  }
  
  spaceTypeChart.setOption(option)
}

watch(revenueChartType, () => {
  nextTick(() => {
    if (revenueChart) {
      revenueChart.resize()
    }
  })
})

onMounted(() => {
  nextTick(() => {
    initRevenueChart()
    initSpaceTypeChart()
  })
  
  const handleResize = () => {
    if (revenueChart) revenueChart.resize()
    if (spaceTypeChart) spaceTypeChart.resize()
  }
  
  window.addEventListener('resize', handleResize)
})
</script>

<style lang="scss" scoped>
.dashboard-container {
  .mb-20 {
    margin-bottom: 20px;
  }
  
  .mt-20 {
    margin-top: 20px;
  }
}

.stat-card {
  .stat-content {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 15px;
    
    .stat-info {
      .stat-value {
        font-size: 28px;
        font-weight: 600;
        color: #303133;
        line-height: 1;
      }
      
      .stat-label {
        font-size: 14px;
        color: #909399;
        margin-top: 8px;
      }
    }
    
    .stat-icon {
      width: 60px;
      height: 60px;
      border-radius: 12px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: #fff;
    }
  }
  
  .stat-footer {
    display: flex;
    align-items: center;
    font-size: 12px;
    padding-top: 10px;
    border-top: 1px solid #f4f4f5;
    
    .increase {
      color: #67c23a;
      margin-right: 5px;
    }
    
    .decrease {
      color: #f56c6c;
      margin-right: 5px;
    }
    
    .text {
      color: #909399;
    }
  }
}

.chart-card {
  height: 100%;
  
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  
  .chart-container {
    height: 300px;
    width: 100%;
  }
}
</style>
