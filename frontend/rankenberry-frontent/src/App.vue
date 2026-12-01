<template>
  <div class="mq-shell">
    <aside class="mq-sidebar" :class="{ 'is-open': mobileOpen }">
      <div class="mq-brand">
        <div class="mq-brand-badge">MQ</div>
        <div>
          <div class="mq-brand-title">MarketIQ</div>
          <div class="mq-brand-sub">Evidence-Based BI</div>
        </div>
      </div>

      <div class="mq-nav-section">
        <div class="mq-nav-label">Platform</div>
        <router-link to="/" class="mq-nav-link" exact-active-class="is-active-nav" @click="mobileOpen = false">
          How it works
        </router-link>
        <router-link to="/overview" class="mq-nav-link" @click="mobileOpen = false">Overview</router-link>
        <router-link to="/discover" class="mq-nav-link" @click="mobileOpen = false">
          Explore markets
        </router-link>
        <router-link to="/demand-zones" class="mq-nav-link" @click="mobileOpen = false">
          Demand Zones
        </router-link>
        <router-link to="/businesses" class="mq-nav-link" @click="mobileOpen = false">
          Brands &amp; businesses
        </router-link>
      </div>

      <div class="mq-nav-section">
        <div class="mq-nav-label">Analytical Layers</div>
        <router-link :to="layerLink('basic')" class="mq-nav-link" @click="mobileOpen = false">
          1. Basic Analytics
        </router-link>
        <router-link :to="layerLink('statistical')" class="mq-nav-link" @click="mobileOpen = false">
          2. Statistical Analytics
        </router-link>
        <router-link :to="layerLink('ai')" class="mq-nav-link" @click="mobileOpen = false">
          3. AI Intelligence
        </router-link>
        <router-link :to="layerLink('research')" class="mq-nav-link" @click="mobileOpen = false">
          4. Research-Backed
        </router-link>
      </div>

      <div class="mq-nav-section">
        <div class="mq-nav-label">Operations</div>
        <router-link to="/history" class="mq-nav-link" @click="mobileOpen = false">
          Collection History
        </router-link>
        <router-link to="/device" class="mq-nav-link" @click="mobileOpen = false">
          Raspberry Pi Device
        </router-link>
        <router-link to="/settings" class="mq-nav-link" @click="mobileOpen = false">
          API Settings
        </router-link>
      </div>

      <div class="mq-nav-section">
        <div class="mq-nav-label">Rankenberry SEO Core</div>
        <router-link to="/legacy/rank-table" class="mq-nav-link" @click="mobileOpen = false">
          SEO Rank Table
        </router-link>
        <router-link to="/legacy/add" class="mq-nav-link" @click="mobileOpen = false">
          SEO Projects
        </router-link>
      </div>
    </aside>

    <div class="mq-main">
      <header class="mq-topbar">
        <div class="is-flex is-align-items-center" style="gap: 0.75rem;">
          <button @click="mobileOpen = !mobileOpen" class="button is-small is-light mq-mobile-toggle">
            Menu
          </button>
          <span class="has-text-weight-semibold is-size-6">{{ route.meta?.title || 'MarketIQ' }}</span>
        </div>
        <div class="is-flex is-align-items-center" style="gap: 0.5rem; flex-wrap: wrap;">
          <span class="mq-badge" :class="store.isSerpDemo ? 'mq-badge-demo' : 'mq-badge-live'">
            SERP: {{ store.isSerpDemo ? 'DEMO MODE' : store.settingsSummary?.serp?.provider }}
          </span>
          <span class="mq-badge" :class="store.isLlmDemo ? 'mq-badge-demo' : 'mq-badge-live'">
            AI: {{ store.isLlmDemo ? 'UNAVAILABLE' : store.settingsSummary?.llm?.provider }}
          </span>
          <span class="mq-badge mq-badge-info">Research: OpenAlex</span>
        </div>
      </header>

      <main class="mq-content">
        <router-view v-slot="{ Component }"><transition name="mq-page" mode="out-in"><component :is="Component" /></transition></router-view>
      </main>

      <footer class="mq-footer">
        <span>MarketIQ – Evidence-Based Business Intelligence Platform (Built on Rankenberry)</span>
        <span>Licensed under GNU AGPL-3.0 · All observations timestamped &amp; source-attributed</span>
      </footer>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useMarketIQStore } from './stores/marketiq'

const route = useRoute()
const store = useMarketIQStore()
const mobileOpen = ref(false)

const layerLink = (layer) => {
  const id = route.params.id || store.selectedBusiness?.id || store.businesses[0]?.id
  return id ? `/businesses/${id}/${layer}` : `/analytics/${layer}`
}

watch(
  () => route.meta.title,
  (newTitle) => {
    document.title = `MarketIQ – ${newTitle || 'Business Intelligence'}`
  },
  { immediate: true }
)

onMounted(async () => {
  try {
    await store.fetchSettings()
  } catch (e) {
    console.warn('Settings load deferred:', e)
  }
})
</script>
