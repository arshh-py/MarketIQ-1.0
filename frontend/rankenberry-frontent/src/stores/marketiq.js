import { defineStore } from 'pinia'
import axios from 'axios'

const API_URL =
  import.meta.env.VITE_API_URL ||
  '/api'

export const useMarketIQStore = defineStore('marketiq', {
  state: () => ({
    settingsSummary: null,
    overview: null,
    industries: [],
    locations: [],
    businesses: [],
    selectedBusiness: null,
    lastDiscoveryResult: null,
    jobs: [],
    dataSources: [],
    schedules: [],
    device: null,
    loading: false,
    error: null,
  }),

  getters: {
    isSerpDemo: (state) => state.settingsSummary?.serp?.is_demo ?? true,
    isLlmDemo: (state) => state.settingsSummary?.llm?.is_demo ?? true,
  },

  actions: {
    async fetchSettings() {
      const { data } = await axios.get(`${API_URL}/settings`)
      this.settingsSummary = data
      return data
    },

    async fetchDevice() {
      const { data } = await axios.get(`${API_URL}/device`)
      this.device = data
      return data
    },

    async setCollectionService(enabled) {
      const { data } = await axios.post(`${API_URL}/device/collection-service`, { enabled })
      this.device = data
      return data
    },

    async testConnectivity() {
      const { data } = await axios.post(`${API_URL}/settings/test-connectivity`)
      return data
    },

    async fetchOverview() {
      const { data } = await axios.get(`${API_URL}/dashboard/overview`)
      this.overview = data
      if (data.mode) this.settingsSummary = data.mode
      return data
    },

    async fetchReferenceData() {
      const [indRes, locRes] = await Promise.all([
        axios.get(`${API_URL}/industries`),
        axios.get(`${API_URL}/locations`),
      ])
      this.industries = indRes.data
      this.locations = locRes.data
    },

    async discoverBusinesses(payload) {
      this.loading = true
      this.error = null
      try {
        const { data } = await axios.post(`${API_URL}/discover`, payload)
        this.lastDiscoveryResult = data
        await this.fetchBusinesses()
        await this.fetchReferenceData()
        return data
      } catch (err) {
        this.error = err.response?.data?.detail || err.message
        throw err
      } finally {
        this.loading = false
      }
    },

    async fetchBusinesses(filters = {}) {
      const params = {}
      if (filters.industry_id) params.industry_id = filters.industry_id
      if (filters.location_id) params.location_id = filters.location_id
      if (filters.search) params.search = filters.search
      const { data } = await axios.get(`${API_URL}/businesses`, { params })
      this.businesses = data
      return data
    },

    async fetchBusinessProfile(businessId) {
      const { data } = await axios.get(`${API_URL}/businesses/${businessId}`)
      this.selectedBusiness = data
      return data
    },

    async addManualBusiness(payload) {
      const { data } = await axios.post(`${API_URL}/businesses`, payload)
      await this.fetchBusinesses()
      return data
    },

    async collectBusinessSnapshot(businessId, keyword = null) {
      const { data } = await axios.post(`${API_URL}/businesses/${businessId}/collect-snapshot`, {
        keyword,
      })
      await this.fetchBusinessProfile(businessId)
      return data
    },

    async addPriceObservation(businessId, payload) {
      const { data } = await axios.post(`${API_URL}/businesses/${businessId}/prices`, payload)
      return data
    },

    async addReviewObservation(businessId, payload) {
      const { data } = await axios.post(`${API_URL}/businesses/${businessId}/reviews`, payload)
      return data
    },

    async fetchBasicAnalytics(businessId) {
      const { data } = await axios.get(`${API_URL}/businesses/${businessId}/basic-analytics`)
      return data
    },

    async fetchStatisticalAnalytics(businessId, params = {}) {
      const { data } = await axios.get(`${API_URL}/businesses/${businessId}/statistical-analytics`, {
        params,
      })
      return data
    },

    async fetchAIAnalyses(businessId) {
      const { data } = await axios.get(`${API_URL}/businesses/${businessId}/ai-intelligence`)
      return data.analyses
    },

    async generateAIAnalysis(businessId, focusQuestion = null) {
      const { data } = await axios.post(`${API_URL}/businesses/${businessId}/ai-intelligence`, {
        focus_question: focusQuestion,
      })
      return data
    },

    async fetchResearchIntelligence(businessId) {
      const { data } = await axios.get(`${API_URL}/businesses/${businessId}/research-intelligence`)
      return data.findings
    },

    async discoverResearch(businessId, payload = {}) {
      const { data } = await axios.post(`${API_URL}/businesses/${businessId}/research-intelligence`, payload)
      return data
    },

    async fetchJobs(status = null) {
      const params = status ? { status } : {}
      const { data } = await axios.get(`${API_URL}/jobs`, { params })
      this.jobs = data
      return data
    },

    async fetchDataSources() {
      const { data } = await axios.get(`${API_URL}/data-sources`)
      this.dataSources = data
      return data
    },

    async fetchSchedules() {
      const { data } = await axios.get(`${API_URL}/marketiq-schedules`)
      this.schedules = data
      return data
    },

    async createSchedule(payload) {
      const { data } = await axios.post(`${API_URL}/marketiq-schedules`, payload)
      await this.fetchSchedules()
      return data
    },

    async deleteSchedule(id) {
      await axios.delete(`${API_URL}/marketiq-schedules/${id}`)
      this.schedules = this.schedules.filter((s) => s.id !== id)
    },
  },
})
