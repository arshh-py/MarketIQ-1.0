<template>
  <div>
    <div class="mq-device-hero mb-5">
      <div>
        <span class="mq-badge mq-badge-info">HARDWARE REFERENCE</span>
        <h1 class="title is-3 mt-3 mb-2">Raspberry Pi integration concept</h1>
        <p class="subtitle is-6 mb-0">A future edge node could run scheduled collection and store evidence locally. It is not connected to this deployment.</p>
        <div class="buttons mt-4"><router-link to="/discover" class="button is-primary">Explore a market →</router-link><router-link to="/history" class="button is-light">Set up collection</router-link></div>
      </div>
      <div class="mq-device-art">
        <img src="https://assets.raspberrypi.com/static/51035ec4c2f8f630b3d26c32e90c93f1/6e7df/zero2-hero.png" alt="Raspberry Pi Zero 2 W board" />
        <a href="https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/" target="_blank" rel="noopener noreferrer">Image: Raspberry Pi ↗</a>
      </div>
    </div>

    <div v-if="loading" class="notification is-info is-light">Loading device status…</div>
    <div v-else-if="error" class="notification is-danger is-light">Device offline or unreachable: {{ error }} <button class="button is-small is-light ml-2" @click="load">Retry</button></div>
    <template v-else-if="device">
      <div class="columns is-multiline">
        <div class="column is-7">
          <div class="mq-card">
            <div class="is-flex is-justify-content-space-between is-align-items-start is-flex-wrap-wrap" style="gap: 1rem;">
              <div>
                <h2 class="title is-5 mb-1">{{ device.device_name }}</h2>
                <p class="is-size-7 has-text-grey mb-3">{{ device.mode === 'local_development' ? 'Current backend host telemetry; no connected Pi is detected.' : 'Backend is running on a Raspberry Pi.' }}</p>
                <span class="mq-badge mq-badge-live">{{ device.connection_status }}</span>
              </div>
              <div class="has-text-right">
                <div class="is-size-7 has-text-grey mb-1">Collection service</div>
                <button class="button is-small" :class="device.collection_service_running ? 'is-danger is-light' : 'is-primary'" :disabled="changing" @click="toggleService">
                  {{ changing ? 'Updating…' : (device.collection_service_running ? 'Turn collection OFF' : 'Turn collection ON') }}
                </button>
              </div>
            </div>
            <div class="mq-device-grid mt-5">
              <div><span>Last heartbeat</span><strong>{{ formatDate(device.last_heartbeat) }}</strong></div>
              <div><span>Last live collection</span><strong>{{ formatDate(device.last_successful_collection) }}</strong></div>
              <div><span>CPU usage</span><strong>{{ device.cpu_usage ?? 'Data unavailable' }}</strong></div>
              <div><span>RAM usage</span><strong>{{ device.ram_usage ?? 'Data unavailable' }}</strong></div>
              <div><span>Storage used</span><strong>{{ storageUsed }}</strong></div>
            </div>
            <p class="is-size-7 has-text-grey mt-4">{{ device.telemetry_note }} The toggle starts or pauses scheduled collection only; it cannot cut physical Pi power.</p>
            <p class="is-size-7 mt-2">Create an every-5-hours schedule in Collection History. It runs while this backend is online; historical charts build from real collections. AI analysis requires an external provider and is generated separately.</p>
          </div>
        </div>
        <div class="column is-5">
          <div class="mq-card" style="height:100%">
            <h2 class="title is-5">Proposed Pi workflow</h2>
            <ol class="mq-flow-list">
              <li>Periodically collects SERP data through the configured API.</li>
              <li>Stores timestamped observations locally.</li>
              <li>Runs lightweight processing and exposes the backend.</li>
              <li>Uses external AI and research services when required.</li>
            </ol>
          </div>
        </div>
        <div class="column is-12">
          <div class="mq-card">
            <h2 class="title is-5">Proposed data flow</h2>
            <div class="mq-architecture">
              <span>Search Engine<br>/ Scrapingdog API</span><b>↓</b><span>Raspberry Pi<br>Zero 2 W</span><b>↓</b><span>MarketIQ<br>Backend</span><b>↓</b><span>Local<br>Database</span><b>↓</b><span>Analytics + AI<br>+ Research</span><b>↓</b><span>Web<br>Dashboard</span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useMarketIQStore } from '../../stores/marketiq'

const store = useMarketIQStore()
const device = computed(() => store.device)
const loading = ref(true)
const changing = ref(false)
const error = ref(null)
const formatDate = (value) => value ? new Date(value).toLocaleString() : 'Data unavailable'
const storageUsed = computed(() => {
  if (!device.value?.storage?.total_bytes) return 'Data unavailable'
  return `${Math.round((device.value.storage.used_bytes / device.value.storage.total_bytes) * 100)}%`
})
const load = async () => { try { await store.fetchDevice(); error.value = null } catch (e) { error.value = e.response?.data?.detail || e.message } finally { loading.value = false } }
const toggleService = async () => { changing.value = true; error.value = null; try { await store.setCollectionService(!device.value.collection_service_running) } catch (e) { error.value = e.response?.data?.detail || e.message } finally { changing.value = false } }
let timer
onMounted(() => { load(); timer = window.setInterval(load, 30000) })
onUnmounted(() => window.clearInterval(timer))
</script>
