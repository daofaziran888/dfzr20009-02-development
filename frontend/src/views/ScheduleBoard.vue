<template>
  <section class="page" data-module="schedule-board">
    <header class="page-head">
      <div>
        <h2>经费排课看板</h2>
        <p class="page-desc">同一屏核对各班用款与档期，确认开班用款承诺；按分核算，剩余经费不得透支，原拨款撤回后不得开新班。</p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/funding">前往传承经费工作台</RouterLink>
        <button class="btn primary" data-testid="board-reload" type="button" @click="reload">刷新看板</button>
      </div>
    </header>

    <p v-if="state === 'loading'" role="status">正在读取经费排课看板…</p>
    <p v-else-if="state === 'error'" role="alert" class="error-text">看板暂时无法读取。 <button class="btn" @click="reload">重试</button></p>

    <template v-if="state === 'ready'">
      <h3 class="section-title">拨款余额（按分核算）</h3>
      <div class="table-scroll">
        <table class="data-table" data-testid="fund-table">
          <thead>
            <tr>
              <th>登记编号</th><th>拨款来源</th><th>拨款金额</th><th>已用金额</th>
              <th>在途预留</th><th>可承诺余额</th><th>状态</th><th>余额可用性</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="fund in board.funds" :key="fund.id" :data-testid="`fund-row-${fund.id}`">
              <td>{{ fund['登记编号'] }}</td>
              <td>{{ fund['拨款来源'] }}</td>
              <td>{{ money(fund['金额']) }}</td>
              <td>{{ money(fund['已用金额']) }}</td>
              <td>{{ money(fund['在途预留']) }}</td>
              <td><strong>{{ money(fund['可承诺余额']) }}</strong></td>
              <td><span class="status-badge" :class="statusClass(String(fund.status))">{{ fund.status }}</span></td>
              <td>
                <span v-if="fund['余额可用']" class="tag tag-ok">可用</span>
                <span v-else class="tag tag-off">已撤回，不可用</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="section-title">开班用款承诺</h3>
      <div class="table-scroll">
        <table class="data-table" data-testid="commitment-table">
          <thead>
            <tr>
              <th>承诺编号</th><th>课程</th><th>关联拨款</th><th>申请金额</th>
              <th>已用金额</th><th>承诺剩余</th><th>材料送齐日</th><th>进场日期</th>
              <th>状态</th><th>可执行动作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in board.commitments" :key="c.id" :data-testid="`commit-row-${c.id}`" :data-status="String(c.status)">
              <td>{{ c['登记编号'] }}</td>
              <td>
                <RouterLink class="cross-ref-link" to="/training">{{ c['课程名称'] }}</RouterLink>
                <span v-if="c['课程状态']" class="sub">{{ c['课程状态'] }}</span>
              </td>
              <td>
                {{ c['拨款来源'] ?? '—' }}
                <span v-if="c['拨款状态']" class="sub">{{ c['拨款状态'] }}</span>
              </td>
              <td>{{ money(c['申请金额']) }}</td>
              <td>{{ money(c['已用金额']) }}</td>
              <td>{{ money(c['承诺剩余']) }}</td>
              <td>{{ c['材料送齐日'] ?? '—' }}</td>
              <td>{{ c['进场日期'] ?? '—' }}</td>
              <td><span class="status-badge" :class="statusClass(String(c.status))">{{ c.status }}</span></td>
              <td class="row-actions">
                <button
                  v-if="c.status === '待确认'"
                  class="link"
                  type="button"
                  :data-testid="`action-confirm-${c.id}`"
                  @click="commitAction(c.id, '确认承诺')"
                >确认承诺</button>
                <button
                  v-if="c.status === '待确认'"
                  class="link danger"
                  type="button"
                  :data-testid="`action-reject-${c.id}`"
                  @click="commitAction(c.id, '驳回申请')"
                >驳回申请</button>
                <button
                  v-if="c.status === '已确认'"
                  class="link danger"
                  type="button"
                  :data-testid="`action-release-${c.id}`"
                  @click="commitAction(c.id, '释放承诺')"
                >改期取消/释放</button>
                <span v-else-if="c.status !== '待确认'" class="sub">—</span>
              </td>
            </tr>
            <tr v-if="!board.commitments.length">
              <td colspan="10" class="empty-state">暂无开班用款承诺</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="section-title">各班档期</h3>
      <div class="table-scroll">
        <table class="data-table" data-testid="schedule-table">
          <thead>
            <tr>
              <th>课程登记编号</th><th>课程名称</th><th>授课师傅</th><th>学时安排</th>
              <th>材料送齐日</th><th>进场日期</th><th>课程状态</th><th>关联承诺</th><th>申请金额</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in board.schedule" :key="row.training_id" :data-testid="`schedule-row-${row.training_id}`">
              <td>{{ row['登记编号'] }}</td>
              <td>{{ row['课程名称'] }}</td>
              <td>{{ row['授课师傅'] }}</td>
              <td>{{ row['学时安排'] }}</td>
              <td>{{ row['材料送齐日'] ?? '—' }}</td>
              <td>{{ row['进场日期'] ?? '—' }}</td>
              <td><span class="status-badge" :class="statusClass(String(row['课程状态']))">{{ row['课程状态'] }}</span></td>
              <td>{{ row['承诺编号'] ?? '—' }}<span v-if="row['承诺状态']" class="sub">{{ row['承诺状态'] }}</span></td>
              <td>{{ row['申请金额'] == null ? '—' : money(Number(row['申请金额'])) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <footer class="page-foot">
      <span>承诺按分核算：可承诺余额 = 拨款金额 − 已用金额 − 在途预留；改期取消只释放未用承诺，已发生用款保留原课程。</span>
      <span v-if="message" :class="messageOk ? 'ok-text' : 'error-text'" data-testid="board-message">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { fetchScheduleBoard, runAction } from '@/api/backend-service'
import type { ScheduleBoardResult } from '@/data/types'

const board = ref<ScheduleBoardResult>({ funds: [], commitments: [], schedule: [] })
const state = ref<'loading' | 'ready' | 'error'>('loading')
const message = ref('')
const messageOk = ref(true)

function money(value: number): string {
  return `¥${Number(value || 0).toFixed(2)}`
}

function statusClass(status: string): string {
  const map: Record<string, string> = {
    已确认: 'status-confirmed',
    待确认: 'status-pending',
    已撤回: 'status-withdrawn',
    已释放: 'status-withdrawn',
    已驳回: 'status-fail',
    草稿: 'status-draft',
  }
  return map[status] ?? ''
}

async function reload() {
  state.value = 'loading'
  message.value = ''
  try {
    board.value = await fetchScheduleBoard()
    state.value = 'ready'
  } catch (error) {
    state.value = 'error'
    message.value = error instanceof Error ? error.message : '看板读取失败'
    messageOk.value = false
  }
}

async function commitAction(id: number, action: string) {
  message.value = ''
  try {
    const result = await runAction('fund_commitment', id, action)
    message.value = result.message
    messageOk.value = result.ok
    if (!result.ok) return
    await reload()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '操作失败'
    messageOk.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.section-title {
  font-size: 16px;
  margin: 20px 0 10px;
  color: var(--muted);
}
.status-badge {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 0.8rem;
  font-weight: 500;
}
.status-confirmed { background: #e6f7e6; color: #2e7d32; }
.status-pending { background: #fff3e0; color: #e65100; }
.status-withdrawn { background: #fce4ec; color: #c62828; }
.status-draft { background: #e3f2fd; color: #1565c0; }
.status-fail { background: #ffebee; color: #b71c1c; }
.tag {
  display: inline-block;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 0.78rem;
}
.tag-ok { background: #e6f7e6; color: #2e7d32; }
.tag-off { background: #fce4ec; color: #c62828; }
.sub {
  display: block;
  font-size: 0.72rem;
  color: var(--muted);
  margin-top: 2px;
}
.cross-ref-link {
  color: var(--brand);
  text-decoration: none;
  border-bottom: 1px dashed var(--brand);
}
.link.danger {
  color: #b42318;
}
.ok-text {
  color: #2e7d32;
}
</style>
