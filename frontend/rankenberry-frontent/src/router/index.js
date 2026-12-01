import { createRouter, createWebHistory } from 'vue-router'
import DashboardView from '../components/views/DashboardView.vue'
import DiscoveryView from '../components/views/DiscoveryView.vue'
import BusinessesView from '../components/views/BusinessesView.vue'
import BusinessProfileView from '../components/views/BusinessProfileView.vue'
import Layer1BasicView from '../components/views/Layer1BasicView.vue'
import Layer2StatisticalView from '../components/views/Layer2StatisticalView.vue'
import Layer3AIView from '../components/views/Layer3AIView.vue'
import Layer4ResearchView from '../components/views/Layer4ResearchView.vue'
import SettingsView from '../components/views/SettingsView.vue'
import CollectionHistoryView from '../components/views/CollectionHistoryView.vue'
import DeviceView from '../components/views/DeviceView.vue'
import DemandZonesView from '../components/views/DemandZonesView.vue'

// Legacy Rankenberry SEO Rank Tracker components preserved for backwards compatibility
import RankTable from '../components/RankTable.vue'
import AddKeywordDomain from '../components/AddKeywordDomain.vue'
import KeywordManagement from '../components/KeywordManagement.vue'
import SchedulePull from '../components/SchedulePull.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'Home', component: DeviceView, meta: { title: 'How MarketIQ Works' } },
    { path: '/overview', name: 'Dashboard', component: DashboardView, meta: { title: 'Dashboard' } },
    { path: '/discover', name: 'Discovery', component: DiscoveryView, meta: { title: 'Industry & Location Discovery' } },
    { path: '/demand-zones', name: 'DemandZones', component: DemandZonesView, meta: { title: 'Demand Zones' } },
    { path: '/businesses', name: 'Businesses', component: BusinessesView, meta: { title: 'Discovered Businesses' } },
    { path: '/businesses/:id', name: 'BusinessProfile', component: BusinessProfileView, meta: { title: 'Business Profile' } },
    { path: '/businesses/:id/basic', name: 'BusinessBasicAnalytics', component: Layer1BasicView, meta: { title: 'Basic Analytics' } },
    { path: '/businesses/:id/statistical', name: 'BusinessStatisticalAnalytics', component: Layer2StatisticalView, meta: { title: 'Statistical Analytics' } },
    { path: '/businesses/:id/ai', name: 'BusinessAIIntelligence', component: Layer3AIView, meta: { title: 'AI Intelligence' } },
    { path: '/businesses/:id/research', name: 'BusinessResearchIntelligence', component: Layer4ResearchView, meta: { title: 'Research-Backed Intelligence' } },
    { path: '/analytics/basic', name: 'BasicAnalytics', component: Layer1BasicView, meta: { title: 'Basic Analytics' } },
    { path: '/analytics/statistical', name: 'StatisticalAnalytics', component: Layer2StatisticalView, meta: { title: 'Statistical Analytics' } },
    { path: '/analytics/ai', name: 'AIIntelligence', component: Layer3AIView, meta: { title: 'AI Intelligence' } },
    { path: '/analytics/research', name: 'ResearchIntelligence', component: Layer4ResearchView, meta: { title: 'Research-Backed Intelligence' } },
    { path: '/settings', name: 'APISettings', component: SettingsView, meta: { title: 'API Settings' } },
    { path: '/history', name: 'CollectionHistory', component: CollectionHistoryView, meta: { title: 'Data Collection History' } },
    { path: '/device', name: 'RaspberryPiDevice', component: DeviceView, meta: { title: 'Raspberry Pi Device' } },
    // Preserved Rankenberry routes
    { path: '/legacy/rank-table', name: 'LegacyRankTable', component: RankTable, meta: { title: 'SEO Rank Table (Rankenberry)' } },
    { path: '/legacy/add', name: 'LegacyAddProject', component: AddKeywordDomain, meta: { title: 'SEO Projects' } },
    { path: '/legacy/keywords', name: 'LegacyKeywords', component: KeywordManagement, meta: { title: 'SEO Keywords' } },
    { path: '/legacy/schedule', name: 'LegacySchedule', component: SchedulePull, meta: { title: 'SEO Schedule' } },
  ],
})

export default router
