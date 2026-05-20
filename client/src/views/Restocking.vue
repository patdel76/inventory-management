<template>
  <div class="restocking">
    <div class="page-header">
      <h2>Restocking</h2>
      <p>Set a budget and place a restocking order based on forecasted demand.</p>
    </div>

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">Budget</h3>
      </div>
      <div class="budget-controls">
        <div class="slider-row">
          <input
            type="range"
            min="0"
            max="500000"
            step="1000"
            v-model.number="budget"
            class="budget-slider"
          />
          <div class="budget-display">
            <span class="budget-value">{{ formatCurrency(budget, currentCurrency) }}</span>
            <span class="budget-caption">Available budget</span>
          </div>
        </div>
      </div>
      <div class="stats-grid budget-stats">
        <div class="stat-card">
          <div class="stat-label">Items Recommended</div>
          <div class="stat-value">{{ itemCount }}</div>
        </div>
        <div class="stat-card" :class="totalCost > budget ? 'danger' : 'success'">
          <div class="stat-label">Total Cost</div>
          <div class="stat-value">{{ formatCurrency(totalCost, currentCurrency) }}</div>
        </div>
        <div class="stat-card" :class="remainingBudget < 0 ? 'danger' : 'info'">
          <div class="stat-label">Remaining Budget</div>
          <div class="stat-value">{{ formatCurrency(Math.max(0, remainingBudget), currentCurrency) }}</div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">Recommended Items</h3>
      </div>

      <div v-if="loading" class="loading">Loading recommendations...</div>
      <div v-else-if="error" class="error">{{ error }}</div>
      <div v-else-if="recommendations.length === 0" class="loading">
        No items fit the current budget. Try increasing the slider.
      </div>
      <div v-else class="table-container">
        <table>
          <thead>
            <tr>
              <th>SKU</th>
              <th>Item</th>
              <th>Warehouse</th>
              <th>Category</th>
              <th>Current → Forecast</th>
              <th>Qty to Order</th>
              <th>Unit Cost</th>
              <th>Line Total</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in recommendations" :key="item.sku">
              <td><strong>{{ item.sku }}</strong></td>
              <td>{{ translateProductName(item.item_name) }}</td>
              <td>{{ item.warehouse }}</td>
              <td>
                <span class="badge info">{{ item.category }}</span>
              </td>
              <td class="demand-cell">
                <span class="demand-current">{{ item.current_demand }}</span>
                <span class="demand-arrow"> → </span>
                <span class="demand-forecast">{{ item.forecasted_demand }}</span>
              </td>
              <td><strong>{{ item.quantity }}</strong></td>
              <td>{{ formatCurrency(item.unit_cost, currentCurrency) }}</td>
              <td><strong>{{ formatCurrency(item.line_total, currentCurrency) }}</strong></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="card place-order-card">
      <button
        class="btn-primary"
        :disabled="recommendations.length === 0 || submitting"
        @click="placeOrder"
      >
        {{ submitting ? 'Placing Order...' : 'Place Order' }}
      </button>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

export default {
  name: 'Restocking',
  setup() {
    const router = useRouter()
    const { currentCurrency, translateProductName } = useI18n()

    const budget = ref(50000)
    const recommendations = ref([])
    const loading = ref(false)
    const submitting = ref(false)
    const error = ref(null)

    let debounceTimer = null

    const totalCost = computed(() => {
      return recommendations.value.reduce((sum, item) => sum + item.line_total, 0)
    })

    const remainingBudget = computed(() => {
      return budget.value - totalCost.value
    })

    const itemCount = computed(() => {
      return recommendations.value.length
    })

    const loadRecommendations = async () => {
      loading.value = true
      error.value = null
      try {
        recommendations.value = await api.getRestockingRecommendations(budget.value)
      } catch (err) {
        error.value = 'Failed to load recommendations: ' + err.message
        console.error(err)
      } finally {
        loading.value = false
      }
    }

    watch(budget, () => {
      if (debounceTimer) clearTimeout(debounceTimer)
      debounceTimer = setTimeout(() => {
        loadRecommendations()
      }, 300)
    })

    const placeOrder = async () => {
      if (recommendations.value.length === 0 || submitting.value) return
      submitting.value = true
      error.value = null
      try {
        const items = recommendations.value.map(r => ({
          sku: r.sku,
          name: r.item_name,
          quantity: r.quantity,
          unit_price: r.unit_cost
        }))
        await api.submitRestockingOrder(items)
        router.push('/orders?tab=submitted')
      } catch (err) {
        error.value = 'Failed to place order: ' + err.message
        console.error(err)
      } finally {
        submitting.value = false
      }
    }

    onMounted(() => loadRecommendations())

    return {
      budget,
      recommendations,
      loading,
      submitting,
      error,
      totalCost,
      remainingBudget,
      itemCount,
      currentCurrency,
      translateProductName,
      formatCurrency,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-controls {
  padding: 0.5rem 0 1.25rem;
}

.slider-row {
  display: flex;
  align-items: center;
  gap: 2rem;
}

.budget-slider {
  flex: 1;
  -webkit-appearance: none;
  appearance: none;
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
  outline: none;
  cursor: pointer;
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #0f172a;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.2);
  transition: box-shadow 0.15s ease;
}

.budget-slider::-webkit-slider-thumb:hover {
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.3);
}

.budget-slider::-moz-range-thumb {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #0f172a;
  cursor: pointer;
  border: none;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.2);
}

.budget-display {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  flex-shrink: 0;
  min-width: 140px;
}

.budget-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.025em;
  line-height: 1.1;
}

.budget-caption {
  font-size: 0.75rem;
  color: #64748b;
  font-weight: 500;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-top: 0.25rem;
}

.budget-stats {
  margin-bottom: 0;
}

.demand-cell {
  white-space: nowrap;
}

.demand-current {
  color: #64748b;
}

.demand-arrow {
  color: #94a3b8;
  font-size: 0.75rem;
}

.demand-forecast {
  font-weight: 600;
  color: #059669;
}

.place-order-card {
  display: flex;
  justify-content: flex-end;
}

.btn-primary {
  background: #0f172a;
  color: white;
  border: none;
  padding: 0.625rem 1.25rem;
  border-radius: 6px;
  font-size: 0.938rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s ease;
  min-width: 140px;
}

.btn-primary:hover:not(:disabled) {
  background: #1e293b;
}

.btn-primary:disabled {
  background: #94a3b8;
  cursor: not-allowed;
}
</style>
