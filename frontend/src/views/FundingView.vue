<template>
  <section class="page" data-module="funding">
    <header class="page-head">
      <div>
        <h2>传承经费工作台</h2>
        <p class="page-desc">关联开班用款承诺，凭承诺办理实际核销；同一拨款下重复付款回执只扣一次，已发生用款始终保留在原课程。</p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/schedule-board">前往经费排课看板</RouterLink>
        <button class="btn primary" data-testid="funding-reload" type="button" @click="reload">刷新经费</button>
      </div>
    </header>

    <p v-if="state === 'loading'" role="status">正在读取传承经费…</p>
    <p v-else-if="state === 'error'" role="alert" class="error-text">经费暂时无法读取。 <button class="btn" @click="reload">重试</button></p>

    <template v-if="state === 'ready'">
      <div class="table-scroll">
        <table class="data-table" data-testid="funding-table">
          <thead>
            <tr>
              <th>登记编号</th><th>拨款来源</th><th>金额</th><th>已用金额</th>
              <th>在途预留</th><th>可承诺余额</th><th>状态</th><th>核销操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="fund in funds" :key="fund.id" :data-testid="`funding-row-${fund.id}`">
              <td>{{ fund['登记编号'] }}</td>
              <td>{{ fund['拨款来源'] }}</td>
              <td>{{ money(Number(fund['金额'])) }}</td>
              <td>{{ money(Number(fund['已用金额'])) }}</td>
              <td>{{ money(Number(fund['在途预留'])) }}</td>
              <td><strong>{{ money(Number(fund['可承诺余额'])) }}</strong></td>
              <td><span class="status-badge" :class="statusClass(String(fund.status))">{{ fund.status }}</span></td>
              <td class="row-actions">
                <button
                  class="link"
                  type="button"
                  :data-testid="`open-writeoff-${fund.id}`"
                  :disabled="!fund['余额可用']"
                  @click="openWriteOff(fund)"
                >办理核销</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <div v-if="writeOffTarget" class="modal-backdrop" data-testid="writeoff-modal">
      <form class="modal" @submit.prevent="submitWriteOff">
        <h3>办理实际核销 · {{ writeOffTarget['拨款来源'] }}</h3>
        <p class="modal-hint">
          拨款金额 {{ money(Number(writeOffTarget['金额'])) }}，
          可承诺余额 {{ money(Number(writeOffTarget['可承诺余额'])) }}。
          核销须挂在已确认的开班用款承诺上。
        </p>
        <label class="create-field">
          <span>开班用款承诺</span>
          <select v-model="form.commitmentId" data-testid="writeoff-commitment" required>
            <option value="">— 请选择已确认承诺 —</option>
            <option v-for="c in confirmedCommitments" :key="c.id" :value="c.id">
              {{ c['登记编号'] }}｜{{ c['课程名称'] }}｜剩余 {{ money(c['承诺剩余']) }}
            </option>
          </select>
        </label>
        <label class="create-field">
          <span>核销金额（元）</span>
          <input v-model.number="form.amount" data-testid="writeoff-amount" type="number" min="0.01" step="0.01" required />
        </label>
        <label class="create-field">
          <span>付款回执编号（同拨款内去重）</span>
          <input v-model="form.receiptNo" data-testid="writeoff-receipt" type="text" required />
        </label>
        <p v-if="form.commitmentId" class="modal-hint">
          选中承诺累计已用：{{ money(selectedCommitment?.['已用金额'] ?? 0) }}，
          承诺剩余：{{ money(selectedCommitment?.['承诺剩余'] ?? 0) }}
        </p>
        <div class="page-actions">
          <button class="btn" type="button" @click="writeOffTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-writeoff" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '确认核销' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ funds.length }} 笔拨款；已撤回拨款不计入可用余额，也不能再办理核销。</span>
      <span v-if="message" :class="messageOk ? 'ok-text' : 'error-text'" data-testid="funding-message">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { fetchScheduleBoard, writeOffFunding } from '@/api/backend-service'
import type { BoardCommitment, BoardFund, ScheduleBoardResult } from '@/data/types'

const board = ref<ScheduleBoardResult>({ funds: [], commitments: [], schedule: [] })
const funds = ref<BoardFund[]>([])
const state = ref<'loading' | 'ready' | 'error'>('loading')
const message = ref('')
const messageOk = ref(true)
const submitting = ref(false)
const writeOffTarget = ref<BoardFund | null>(null)
const form = ref({ commitmentId: '', amount: 600, receiptNo: '' })

const confirmedCommitments = computed<BoardCommitment[]>(() =>
  board.value.commitments.filter(
    (c) => writeOffTarget.value != null && c.funding_id === writeOffTarget.value.id && c.status === '已确认',
  ),
)

const selectedCommitment = computed<BoardCommitment | undefined>(() =>
  board.value.commitments.find((c) => String(c.id) === String(form.value.commitmentId)),
)

function money(value: number): string {
  return `¥${Number(value || 0).toFixed(2)}`
}

function statusClass(status: string): string {
  const map: Record<string, string> = {
    已确认: 'status-confirmed',
    待确认: 'status-pending',
    已撤回: 'status-withdrawn',
    草稿: 'status-draft',
  }
  return map[status] ?? ''
}

async function reload() {
  state.value = 'loading'
  message.value = ''
  try {
    board.value = await fetchScheduleBoard()
    funds.value = board.value.funds
    state.value = 'ready'
  } catch (error) {
    state.value = 'error'
    message.value = error instanceof Error ? error.message : '经费读取失败'
    messageOk.value = false
  }
}

function openWriteOff(fund: BoardFund) {
  writeOffTarget.value = fund
  form.value = { commitmentId: '', amount: 600, receiptNo: '' }
  message.value = ''
}

async function submitWriteOff() {
  if (!writeOffTarget.value) return
  submitting.value = true
  message.value = ''
  try {
    const result = await writeOffFunding(
      Number(writeOffTarget.value.id),
      Number(form.value.commitmentId),
      Number(form.value.amount),
      form.value.receiptNo.trim(),
    )
    message.value = result.message
    messageOk.value = result.ok
    if (result.ok) {
      writeOffTarget.value = null
      await reload()
    }
  } catch (error) {
    message.value = error instanceof Error ? error.message : '核销失败'
    messageOk.value = false
  } finally {
    submitting.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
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
.modal-hint {
  font-size: 0.82rem;
  color: var(--muted);
  margin: 0 0 12px;
}
.ok-text { color: #2e7d32; }
.error-text { color: #b42318; }
.link { color: var(--brand); }
</style>
