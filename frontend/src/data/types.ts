/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

export type BoardReceipt = {
  回执编号: string
  金额: number
  重复: boolean
  说明?: string
}

export type BoardFund = EntryRow & {
  金额: number
  已用金额: number
  在途预留: number
  可承诺余额: number
  余额可用: boolean
}

export type BoardCommitment = EntryRow & {
  funding_id: number
  training_id: number
  课程名称: string
  申请金额: number
  已用金额: number
  承诺剩余: number
  拨款来源?: string | null
  拨款状态?: string | null
  课程状态?: string | null
  进场日期?: string | null
  材料送齐日?: string | null
  释放金额?: number
  回执明细?: BoardReceipt[]
}

export type BoardScheduleRow = {
  training_id: number
  课程名称: string
  登记编号: string
  授课师傅: string
  学时安排: string
  课程状态: string
  进场日期?: string | null
  材料送齐日?: string | null
  承诺编号?: string | null
  承诺状态?: string | null
  申请金额?: number | null
  funding_id?: number | null
}

export type ScheduleBoardResult = {
  funds: BoardFund[]
  commitments: BoardCommitment[]
  schedule: BoardScheduleRow[]
}

