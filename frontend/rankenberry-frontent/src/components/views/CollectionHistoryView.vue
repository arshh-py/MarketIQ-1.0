<template>
  <div>
    <h1 class="title is-3 mb-1">Data Collection History &amp; Scheduled Jobs</h1>
    <p class="subtitle is-6 has-text-grey mb-4">
      Full audit trail of SERP discovery runs, snapshot refreshes, errors, and scheduled recurring jobs.
    </p>

    <div class="columns is-multiline mb-4">
      <div class="column is-12">
        <div class="mq-card">
          <h3 class="title is-5 mb-3">Schedule Recurring Discovery</h3>
          <p class="is-size-7 has-text-grey mb-3">The Pi or laptop must remain powered on with MarketIQ running. Each run can use up to five SERP API requests; AI reports are generated separately.</p>
          <form @submit.prevent="addSchedule" class="columns is-vcentered is-multiline">
            <div class="column is-3">
              <input v-model="schedForm.industry" list="sched-ind" class="input is-small" placeholder="Industry" required />
              <datalist id="sched-ind">
                <option v-for="i in store.industries" :key="i.id" :value="i.name" />
              </datalist>
            </div>
            <div class="column is-3">
              <input v-model="schedForm.location" list="sched-loc" class="input is-small" placeholder="Location" required />
              <datalist id="sched-loc">
                <option v-for="l in store.locations" :key="l.id" :value="l.name" />
              </datalist>
            </div>
            <div class="column is-2">
              <input v-model="schedForm.search_terms" class="input is-small" placeholder="Search terms" />
            </div>
            <div class="column is-2">
              <div class="select is-small is-fullwidth">
                <select v-model="schedForm.frequency">
                  <option value="five_hours">Every 5 hours</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </div>
            </div>
            <div class="column is-2">
              <button type="submit" class="button is-primary is-small is-fullwidth">Schedule Job</button>
            </div>
          </form>
          <p v-if="scheduleStatus" class="is-size-7 mb-3">{{ scheduleStatus }}</p>

          <div v-if="store.schedules.length" class="table-container mt-3">
            <table class="table is-fullwidth is-size-7">
              <thead>
                <tr>
                  <th>Industry</th>
                  <th>Location</th>
                  <th>Terms</th>
                  <th>Frequency</th>
                  <th>Next Run</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in store.schedules" :key="s.id">
                  <td>{{ s.industry_name }}</td>
                  <td>{{ s.location_name }}</td>
                  <td>{{ s.search_terms || '—' }}</td>
                  <td>{{ s.frequency }}</td>
                  <td>{{ formatDate(s.next_run) }}</td>
                  <td>
                    <button @click="store.deleteSchedule(s.id)" class="button is-danger is-light is-small">Remove</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <div class="mq-card">
      <div class="is-flex is-justify-content-space-between is-align-items-center mb-3">
        <h3 class="title is-5 mb-0">Collection Job Log</h3>
        <div class="select is-small">
          <select v-model="statusFilter" @change="loadJobs">
            <option value="">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
          </select>
        </div>
      </div>

      <div v-if="loading" class="notification is-info is-light">Loading collection history...</div>
      <div v-else-if="!store.jobs.length" class="mq-empty">No collection jobs recorded yet.</div>
      <div v-else class="table-container">
        <table class="table is-fullwidth is-striped is-size-7">
          <thead>
            <tr>
              <th>ID</th>
              <th>Type</th>
              <th>Industry / Location</th>
              <th>Query / Target</th>
              <th>Provider</th>
              <th>Status</th>
              <th>Items / Dedup</th>
              <th>Timestamp</th>
              <th>Error</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="j in store.jobs" :key="j.id">
              <td>#{{ j.id }}</td>
              <td>{{ j.job_type }}</td>
              <td>{{ j.industry_name || '—' }} · {{ j.location_name || '—' }}</td>
              <td>{{ j.query_text || j.business_name || '—' }}</td>
              <td>
                {{ j.provider }}
                <span v-if="j.is_demo" class="mq-badge mq-badge-demo ml-1">DEMO</span>
              </td>
              <td>
                <span class="mq-badge" :class="j.status === 'failed' ? 'mq-badge-danger' : 'mq-badge-live'">
                  {{ j.status }}
                </span>
              </td>
              <td>{{ j.items_found }} / {{ j.deduplicated_count }}</td>
              <td>{{ formatDate(j.created_at) }}</td>
              <td class="has-text-danger">{{ j.error_message || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useMarketIQStore } from '../../stores/marketiq'

const store = useMarketIQStore()
const loading = ref(true)
const statusFilter = ref('')
const schedForm = ref({
  industry: 'Solar Energy',
  location: 'Jaipur, India',
  search_terms: '',
  frequency: 'five_hours',
})

const formatDate = (iso) => (iso ? new Date(iso).toLocaleString() : '—')
const scheduleStatus = ref('')

const loadJobs = async () => {
  loading.value = true
  try {
    await store.fetchJobs(statusFilter.value || null)
  } finally {
    loading.value = false
  }
}

const addSchedule = async () => {
  try {
    const created = await store.createSchedule(schedForm.value)
    scheduleStatus.value = `Scheduled. Next run: ${formatDate(created.next_run)}.`
  } catch (err) {
    scheduleStatus.value = `Could not schedule: ${err.response?.data?.detail || err.message}`
  }
}

onMounted(async () => {
  await Promise.all([store.fetchReferenceData(), store.fetchSchedules(), loadJobs()])
})
</script>
