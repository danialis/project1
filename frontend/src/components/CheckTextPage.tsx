import { useState } from 'react';
import { Button } from '../components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import { Textarea } from '../components/ui/textarea';
import { Progress } from '../components/ui/progress';
import { Badge } from '../components/ui/badge';
import { Alert, AlertDescription } from '../components/ui/alert';
import { Separator } from '../components/ui/separator';
// ✅ ИСПРАВЛЕНО: Добавлены иконки для бейджей
import { Loader, AlertTriangle, CheckCircle, Shield, Search, Lightbulb, Link as LinkIcon, ThumbsUp, ThumbsDown, XCircle } from 'lucide-react';

// ✅ ИСПРАВЛЕНО: Импортируем обе функции из сервиса
import { checkText, submitVote, DetailedAnalysisResult } from '../utils/factCheckingService';
import { useAuth } from '../hooks/useAuth';

export function CheckTextPage() {
  const { user } = useAuth(); // Нужен для проверки авторизации
  const [text, setText] = useState('');
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [result, setResult] = useState<DetailedAnalysisResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [voteStatus, setVoteStatus] = useState<'up' | 'down' | null>(null);
  const [isVoting, setIsVoting] = useState(false);

  const handleAnalysis = async () => {
    if (!user) {
        setError('Для анализа текста необходимо войти в систему.');
        return;
    }
    if (text.trim().length < 20) {
      setError('Пожалуйста, введите минимум 20 символов для полноценного анализа.');
      return;
    }
    setIsAnalyzing(true);
    setError(null);
    setResult(null);
    setVoteStatus(null);

    try {
      // Логика вызова API остается прежней и правильной
      const analysisResult = await checkText(text);
      setResult(analysisResult);
    } catch (e) {
      const errorMessage = e instanceof Error ? e.message : 'Произошла неизвестная ошибка';
      setError(`Ошибка анализа: ${errorMessage}`);
    } finally {
      setIsAnalyzing(false);
    }
  };

  // ✅ ИСПРАВЛЕНО: Логика голосования теперь использует функцию из сервиса
  const handleVote = async (vote: 1 | -1) => {
    if (!result || !result.analysis_id || isVoting || voteStatus) return;
    
    setIsVoting(true);
    try {
      await submitVote(result.analysis_id, vote);
      setVoteStatus(vote === 1 ? 'up' : 'down');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Не удалось отправить голос');
    } finally {
      setIsVoting(false);
    }
  };

  // ✅ ИСПРАВЛЕНО: Функция теперь корректно обрабатывает 'controversial' и добавляет иконки
  const getVerdictBadge = (verdict: 'real' | 'fake' | 'controversial') => {
    switch (verdict) {
      case 'fake':
        return <Badge variant="destructive" className="text-lg flex items-center gap-2"><XCircle size={20}/>Жалған (Fake)</Badge>;
      case 'real':
        return <Badge className="bg-green-600 text-lg text-white flex items-center gap-2"><CheckCircle size={20}/>Шынайы (Real)</Badge>;
      case 'controversial':
        return <Badge className="bg-orange-500 text-lg text-white flex items-center gap-2"><AlertTriangle size={20}/>Даулы (Controversial)</Badge>;
      default:
        return <Badge variant="secondary" className="text-lg">Белгісіз (Uncertain)</Badge>;
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-900 p-4 sm:p-8">
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Ввод текста (дизайн сохранен) */}
        <Card className="shadow-lg">
          <CardHeader>
            <CardTitle className="flex items-center"><Shield className="mr-2"/>Анализатор TruthLens</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <Textarea
              placeholder="Вставьте сюда текст на русском или английском языке для проверки..."
              value={text}
              onChange={(e) => setText(e.target.value)}
              className="min-h-[150px] text-base"
            />
            <Button onClick={handleAnalysis} disabled={isAnalyzing} className="w-full" size="lg">
              {isAnalyzing ? <><Loader className="mr-2 animate-spin" /> Анализ...</> : 'Проверить'}
            </Button>
            {error && <Alert variant="destructive"><AlertTriangle className="h-4 w-4" /><AlertDescription>{error}</AlertDescription></Alert>}
          </CardContent>
        </Card>

        {/* Индикатор загрузки (дизайн сохранен) */}
        {isAnalyzing && (
          <Card className="p-8 flex flex-col items-center justify-center shadow-lg">
            <Loader className="h-12 w-12 animate-spin text-blue-600 mb-4"/>
            <p className="text-lg font-medium">Выполняем глубокий анализ...</p>
            <p className="text-sm text-slate-500">Это может занять до 30 секунд.</p>
          </Card>
        )}

        {/* Результат анализа (дизайн сохранен, исправлена логика бейджа) */}
        {result && (
          <div className="space-y-6">
            <Card className="shadow-xl">
              <CardHeader className="flex flex-row justify-between items-center">
                <CardTitle>Вердикт</CardTitle>
                {getVerdictBadge(result.verdict)}
              </CardHeader>
              <CardContent>
                 {result.verdict !== 'controversial' ? (
                    <>
                      <p className="text-sm text-slate-600 dark:text-slate-400 mb-2">Уверенность нашей ML-модели</p>
                      <Progress value={result.confidence * 100} className="h-3" />
                      <p className="text-right font-bold text-lg mt-1">{Math.round(result.confidence * 100)}%</p>
                    </>
                 ) : (
                    <Alert variant="destructive">
                        <AlertTriangle className="h-4 w-4" />
                        <AlertDescription>
                        Обнаружен конфликт мнений! Финальный вердикт основан на углубленном анализе "Экспертного Совета", который перепроверил первоначальную оценку.
                        </AlertDescription>
                    </Alert>
                 )}
              </CardContent>
            </Card>

            {/* Остальные карточки с вашим дизайном */}
            <Card className="shadow-lg">
              <CardHeader>
                <CardTitle className="flex items-center"><Lightbulb className="mr-2 text-yellow-500"/>Детальное объяснение</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div>
                  <h4 className="font-semibold mb-1">Исходное утверждение</h4>
                  <blockquote className="border-l-4 pl-4 italic text-slate-700 dark:text-slate-300">"{result.original_statement}"</blockquote>
                </div>
                <Separator/>
                <div>
                  <h4 className="font-semibold mb-1">Анализ на предвзятость</h4>
                  <p className="text-sm">{result.bias_identification}</p>
                </div>
                <Separator/>
                <div>
                  <h4 className="font-semibold mb-1">Объяснение "Экспертного Совета"</h4>
                  <p className="text-sm leading-relaxed">{result.detailed_explanation}</p>
                </div>
              </CardContent>
            </Card>

            <Card className="shadow-lg">
              <CardHeader>
                <CardTitle className="flex items-center"><LinkIcon className="mr-2 text-blue-600"/>Ключевые источники</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {result.sources.length > 0 ? result.sources.map((source, index) => (
                  <a key={index} href={source.url} target="_blank" rel="noopener noreferrer" className="block p-3 bg-slate-100 dark:bg-slate-800 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-700 transition-colors">
                    <p className="font-semibold text-blue-700 dark:text-blue-400">{source.title}</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400 truncate">{source.url}</p>
                    <p className="text-sm mt-1">{source.description}</p>
                  </a>
                )) : <p className="text-sm text-slate-500">Релевантные внешние источники не использовались.</p>}
              </CardContent>
            </Card>

            <Card className="shadow-lg">
              <CardHeader>
                <CardTitle className="flex items-center"><Search className="mr-2 text-gray-500"/>Варианты для дальнейшего поиска</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {result.search_suggestions.map((query, index) => (
                  <a key={index} href={`https://www.google.com/search?q=${encodeURIComponent(query)}`} target="_blank" rel="noopener noreferrer" className="bg-gray-200 dark:bg-gray-700 text-xs rounded-full px-3 py-1 hover:bg-gray-300 dark:hover:bg-gray-600 transition-colors">
                    {query}
                  </a>
                ))}
              </CardContent>
            </Card>

            <Card className="shadow-lg p-6">
                <div className="flex flex-col sm:flex-row justify-center items-center gap-4">
                    <p className="text-sm font-medium text-center">Был ли этот анализ полезен?</p>
                    <div className="flex gap-4">
                        <Button onClick={() => handleVote(1)} disabled={isVoting || voteStatus != null} variant={voteStatus === 'up' ? 'default' : 'outline'} className="bg-green-50 hover:bg-green-100 text-green-800 dark:bg-green-900/50 dark:text-green-300 dark:hover:bg-green-900">
                            <ThumbsUp className="mr-2 h-5 w-5" /> Да
                        </Button>
                        <Button onClick={() => handleVote(-1)} disabled={isVoting || voteStatus != null} variant={voteStatus === 'down' ? 'destructive' : 'outline'} className="bg-red-50 hover:bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-300 dark:hover:bg-red-900">
                            <ThumbsDown className="mr-2 h-5 w-5" /> Нет
                        </Button>
                    </div>
                </div>
                {voteStatus && <p className="text-center text-sm mt-4 text-green-600">Спасибо за ваш отзыв!</p>}
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}
