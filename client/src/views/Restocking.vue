<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const { t, currentCurrency, currentLocale } = useI18n()

const DEBOUNCE_MS = 250

const budget = ref(25000)
const recommendations = ref(null)
const loading = ref(true)
const error = ref(null)
const submitting = ref(false)
const orderError = ref(null)
const successMessage = ref(null)

const items = computed(() => recommendations.value?.items ?? [])
const hasItems = computed(() => items.value.length > 0)

const money = (v) => formatCurrency(v, currentCurrency.value)
const moneyExact = (v) => formatCurrencyWithDecimals(v, currentCurrency.value, 2)

const formatDate = (value) => {
  // new Date('YYYY-MM-DD') is parsed as UTC midnight, which displays as the previous day in
  // timezones behind UTC. Build date-only strings in local time instead.
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value ?? '')
  const d = m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : new Date(value)
  if (isNaN(d.getTime())) return value ?? ''
  return d.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
    year: 'numeric', month: 'short', day: 'numeric'
  })
}

// Monotonic counter so a slow, older response can never overwrite a newer one.
let requestSeq = 0

const loadRecommendations = async () => {
  const seq = ++requestSeq
  loading.value = true
  error.value = null
  try {
    const data = await api.getRestockRecommendations(budget.value)
    if (seq !== requestSeq) return
    recommendations.value = data
  } catch (err) {
    if (seq !== requestSeq) return
    error.value = t('restocking.loadError')
    console.error('Failed to load recommendations:', err)
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

// Debounce slider changes so dragging doesn't fire a request per step.
let debounceTimer = null
watch(budget, () => {
  successMessage.value = null
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(loadRecommendations, DEBOUNCE_MS)
})

const placeOrder = async () => {
  if (!hasItems.value || submitting.value) return
  submitting.value = true
  orderError.value = null
  successMessage.value = null
  try {
    const order = await api.createRestockOrder({
      items: items.value.map(i => ({ sku: i.sku, quantity: i.quantity })),
      budget: budget.value
    })
    successMessage.value = t('restocking.orderSuccess', {
      id: order.id,
      date: formatDate(order.expected_delivery_date)
    })
    // Stock/budget state may have changed server-side; refresh the list.
    clearTimeout(debounceTimer)
    await loadRecommendations()
  } catch (err) {
    orderError.value = t('restocking.orderError')
    console.error('Failed to place order:', err)
  } finally {
    submitting.value = false
  }
}

onMounted(loadRecommendations)
onBeforeUnmount(() => clearTimeout(debounceTimer))
</script>

<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div class="card">
      <div class="budget-row">
        <label for="budget-slider" class="budget-label">{{ t('restocking.budget') }}</label>
        <span class="budget-value">{{ money(budget) }}</span>
      </div>
      <input
        id="budget-slider"
        v-model.number="budget"
        type="range"
        min="0"
        max="100000"
        step="1000"
        class="budget-slider"
      />
      <div class="budget-scale">
        <span>{{ money(0) }}</span>
        <span>{{ money(100000) }}</span>
      </div>
    </div>

    <div v-if="successMessage" class="success-message" role="status">{{ successMessage }}</div>
    <div v-if="orderError" class="error">{{ orderError }}</div>

    <div v-if="error" class="error">{{ error }}</div>
    <div v-else-if="loading && !recommendations" class="loading">{{ t('common.loading') }}</div>
    <template v-else-if="recommendations">
      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.totalCost') }}</div>
          <div class="stat-value">{{ money(recommendations.total_cost) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ money(recommendations.remaining) }}</div>
        </div>
      </div>

      <div class="card" :class="{ refreshing: loading }">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendedItems') }} ({{ items.length }})</h3>
          <button
            type="button"
            class="place-order"
            :disabled="!hasItems || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.submitting') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="!hasItems" class="empty">{{ t('restocking.empty') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.name') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="num">{{ t('restocking.table.currentDemand') }}</th>
                <th class="num">{{ t('restocking.table.forecastedDemand') }}</th>
                <th class="num">{{ t('restocking.table.quantity') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in items" :key="item.sku">
                <td><strong>{{ item.sku }}</strong></td>
                <td>{{ item.name }}</td>
                <td><span :class="['badge', item.trend]">{{ item.trend }}</span></td>
                <td class="num">{{ item.current_demand.toLocaleString() }}</td>
                <td class="num">{{ item.forecasted_demand.toLocaleString() }}</td>
                <td class="num">{{ item.quantity.toLocaleString() }}</td>
                <td class="num">{{ moneyExact(item.unit_cost) }}</td>
                <td class="num"><strong>{{ money(item.line_total) }}</strong></td>
                <td class="num">{{ item.lead_time_days }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.budget-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 0.75rem;
}

.budget-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.budget-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
}

.budget-slider {
  width: 100%;
  accent-color: #2563eb;
}

.budget-scale {
  display: flex;
  justify-content: space-between;
  font-size: 0.75rem;
  color: #64748b;
  margin-top: 0.25rem;
}

.num {
  text-align: right;
}

.refreshing {
  opacity: 0.6;
  transition: opacity 0.15s ease;
}

.empty {
  padding: 2rem;
  text-align: center;
  color: #64748b;
  font-size: 0.938rem;
}

.place-order {
  background: #0f172a;
  color: #ffffff;
  border: 1px solid #0f172a;
  border-radius: 6px;
  padding: 0.5rem 1.25rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.place-order:hover:not(:disabled) {
  background: #1e293b;
}

.place-order:disabled {
  background: #e2e8f0;
  border-color: #e2e8f0;
  color: #64748b;
  cursor: not-allowed;
}

.success-message {
  background: #d1fae5;
  border: 1px solid #a7f3d0;
  color: #065f46;
  padding: 1rem;
  border-radius: 8px;
  margin-bottom: 1.25rem;
  font-size: 0.938rem;
}
</style>
