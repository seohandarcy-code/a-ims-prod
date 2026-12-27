import type { AdminRowColumn } from '../types/api'

// RowEditPanel/AdminRawTable/AdminDbPanel 세 곳이 공유하는 필드 타입 설명 — 한 곳에서만 관리한다.
export const FIELD_TYPE_LABELS: Record<AdminRowColumn['type'], string> = {
  text: '자유 입력',
  money: '금액(숫자만)',
  month: '월',
  date: '날짜',
  month_list: '월 목록(슬래시 구분)',
  money_list: '금액 목록(슬래시 구분)',
  status: '상태값(기존 값 선택 또는 직접 입력)',
}

export function describeFieldType(col: AdminRowColumn): string {
  const parts = [col.label, FIELD_TYPE_LABELS[col.type]]
  if (col.placeholder) parts.push(col.placeholder)
  return parts.join(' · ')
}
