import { useState, useEffect } from 'react';
import { Clock, Shield, ExternalLink, Search, Filter } from 'lucide-react';
import { Button } from './ui/button';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Input } from './ui/input';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from './ui/select';
import { useTranslation } from '../hooks/useTranslation';
import { useAuth } from '../hooks/useAuth';
import { factCheckingService, PredictionHistory, FactCheckResult } from '../utils/factCheckingService';

export function HistoryPage() {
  const { t } = useTranslation();
  const { session } = useAuth();
  const [history, setHistory] = useState<PredictionHistory[]>([]);
  const [filteredHistory, setFilteredHistory] = useState<PredictionHistory[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterLabel, setFilterLabel] = useState<string>('all');
  const [selectedPrediction, setSelectedPrediction] = useState<FactCheckResult | null>(null);

  useEffect(() => {
    if (session) {
      loadHistory();
    } else {
      setLoading(false);
    }
  }, [session]);

  useEffect(() => {
    filterHistory();
  }, [history, searchQuery, filterLabel]);

  const loadHistory = async () => {
    try {
      setLoading(true);
      const historyData = await factCheckingService.getPredictionHistory();
      setHistory(historyData);
    } catch (error) {
      console.error('Failed to load history:', error);
    } finally {
      setLoading(false);
    }
  };

  const filterHistory = () => {
    let filtered = history;

    // Filter by label
    if (filterLabel !== 'all') {
      filtered = filtered.filter(item => item.label === filterLabel);
    }

    // Filter by search query
    if (searchQuery.trim()) {
      filtered = filtered.filter(item => 
        item.text.toLowerCase().includes(searchQuery.toLowerCase())
      );
    }

    setFilteredHistory(filtered);
  };

  const loadPredictionDetails = async (id: string) => {
    try {
      const details = await factCheckingService.getPredictionDetails(id);
      setSelectedPrediction(details);
    } catch (error) {
      console.error('Failed to load prediction details:', error);
    }
  };

  if (!session) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-50 to-blue-50 dark:from-slate-900 dark:to-slate-800 py-8">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
          <Card className="p-8 text-center">
            <CardContent>
              <Shield className="h-16 w-16 mx-auto mb-4 text-slate-400" />
              <h2 className="text-2xl font-bold mb-4">Sign In Required</h2>
              <p className="text-slate-600 dark:text-slate-400 mb-6">
                Please sign in to view your fact-checking history.
              </p>
              <Button>Sign In</Button>
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 to-blue-50 dark:from-slate-900 dark:to-slate-800 py-8">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        {/* Header */}
        <div className="text-center mb-8">
          <h1 className="text-3xl sm:text-4xl font-bold text-slate-900 dark:text-white mb-4">
            {t('history')}
          </h1>
          <p className="text-xl text-slate-600 dark:text-slate-300">
            Your fact-checking history and analysis results
          </p>
        </div>

        {/* Filters */}
        <div className="flex flex-col sm:flex-row gap-4 mb-8">
          <div className="flex-1">
            <Input
              placeholder="Search your history..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full"
              icon={<Search className="h-4 w-4" />}
            />
          </div>
          <Select value={filterLabel} onValueChange={setFilterLabel}>
            <SelectTrigger className="w-full sm:w-48">
              <SelectValue placeholder="Filter by result" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Results</SelectItem>
              <SelectItem value="TRUE">True</SelectItem>
              <SelectItem value="FAKE">Fake</SelectItem>
              <SelectItem value="UNCERTAIN">Uncertain</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {loading ? (
          <div className="text-center py-12">
            <div className="animate-spin h-8 w-8 border-4 border-blue-500 border-t-transparent rounded-full mx-auto mb-4"></div>
            <p className="text-slate-600 dark:text-slate-400">Loading history...</p>
          </div>
        ) : filteredHistory.length === 0 ? (
          <Card className="p-8 text-center">
            <CardContent>
              <Clock className="h-16 w-16 mx-auto mb-4 text-slate-400" />
              <h2 className="text-xl font-bold mb-2">
                {history.length === 0 ? 'No History Yet' : 'No Results Found'}
              </h2>
              <p className="text-slate-600 dark:text-slate-400">
                {history.length === 0 
                  ? 'Start fact-checking to see your analysis history here.'
                  : 'Try adjusting your search or filter criteria.'
                }
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-6">
            {filteredHistory.map((item) => (
              <Card 
                key={item.id} 
                className="hover:shadow-lg transition-shadow cursor-pointer"
                onClick={() => loadPredictionDetails(item.id)}
              >
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between">
                    <Badge className={factCheckingService.getClassificationColor(item.label)}>
                      {t(item.label.toLowerCase() as any)}
                    </Badge>
                    <span className="text-sm text-slate-500">
                      {Math.round(item.confidence * 100)}%
                    </span>
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="text-sm text-slate-600 dark:text-slate-400 mb-3 line-clamp-3">
                    {item.text}
                  </p>
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span className="flex items-center">
                      <Clock className="h-3 w-3 mr-1" />
                      {new Date(item.created_at).toLocaleDateString()}
                    </span>
                    <span>{item.language.toUpperCase()}</span>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}

        {/* Prediction Details Modal */}
        {selectedPrediction && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
            <Card className="max-w-4xl w-full max-h-[90vh] overflow-y-auto">
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center">
                    <Shield className="h-5 w-5 mr-2" />
                    Analysis Details
                  </CardTitle>
                  <Button 
                    variant="ghost" 
                    size="sm"
                    onClick={() => setSelectedPrediction(null)}
                  >
                    ✕
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="space-y-6">
                {/* Classification */}
                <div className="flex items-center justify-between">
                  <Badge className={factCheckingService.getClassificationColor(selectedPrediction.label)}>
                    {t(selectedPrediction.label.toLowerCase() as any)}
                  </Badge>
                  <span className="text-sm font-medium">
                    {Math.round(selectedPrediction.confidence * 100)}% confidence
                  </span>
                </div>

                {/* Explanation */}
                <div>
                  <h4 className="font-medium mb-2">{t('explanation')}</h4>
                  <p className="text-sm text-slate-600 dark:text-slate-400">
                    {selectedPrediction.explanation}
                  </p>
                </div>

                {/* Reasoning Points */}
                {selectedPrediction.reasoning_points && selectedPrediction.reasoning_points.length > 0 && (
                  <div>
                    <h4 className="font-medium mb-2">{t('reasoningPoints')}</h4>
                    <ul className="space-y-1">
                      {selectedPrediction.reasoning_points.map((point, index) => (
                        <li key={index} className="flex items-start space-x-2">
                          <div className="w-2 h-2 bg-blue-500 rounded-full mt-2 flex-shrink-0" />
                          <span className="text-sm text-slate-600 dark:text-slate-400">{point}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Sources */}
                {selectedPrediction.sources && selectedPrediction.sources.length > 0 && (
                  <div>
                    <h4 className="font-medium mb-2">{t('sources')}</h4>
                    <div className="space-y-2">
                      {selectedPrediction.sources.map((source, index) => (
                        <div key={index} className="p-3 bg-slate-50 dark:bg-slate-800 rounded-lg">
                          <div className="flex items-center justify-between">
                            <div className="flex-1 min-w-0">
                              <div className="font-medium text-sm mb-1">{source.title}</div>
                              <div className="text-xs text-slate-500 mb-1">{source.snippet}</div>
                              <a 
                                href={source.url} 
                                target="_blank" 
                                rel="noopener noreferrer"
                                className="text-xs text-blue-600 hover:underline"
                              >
                                {source.url}
                              </a>
                            </div>
                            <ExternalLink className="h-4 w-4 text-slate-400 ml-2" />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="text-xs text-slate-500 pt-4 border-t">
                  Analyzed on {new Date(selectedPrediction.timestamp).toLocaleString()}
                </div>
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}