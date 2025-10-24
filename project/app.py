from flask import Flask, request, jsonify
from flask_cors import CORS
import spotipy
from spotipy.oauth2 import SpotifyClientCredentials
import boto3
import os
import base64
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)
CORS(app)

# Initialize Spotify client
CLIENT_ID = os.environ.get('SPOTIFY_CLIENT_ID')
CLIENT_SECRET = os.environ.get('SPOTIFY_CLIENT_SECRET')

sp = spotipy.Spotify(auth_manager=SpotifyClientCredentials(
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET
))

# Initialize AWS Rekognition client
rekognition = boto3.client(
    'rekognition',
    aws_access_key_id=os.environ.get('AWS_ACCESS_KEY_ID'),
    aws_secret_access_key=os.environ.get('AWS_SECRET_ACCESS_KEY'),
    region_name=os.environ.get('AWS_REGION', 'us-east-1')
)

# Emotion to mood mapping (AWS Rekognition emotions)
EMOTION_TO_MOOD = {
    'HAPPY': 'happy',
    'SAD': 'sad',
    'ANGRY': 'energetic',
    'CALM': 'calm',
    'CONFUSED': 'calm',
    'DISGUSTED': 'energetic',
    'SURPRISED': 'energetic',
    'FEAR': 'calm'
}

# Mood configurations with search queries
MOOD_CONFIG = {
    'happy': {
        'queries': ['happy music', 'upbeat songs', 'feel good hits', 'cheerful pop'],
        'genres': ['pop', 'dance', 'indie'],
    },
    'sad': {
        'queries': ['sad songs', 'emotional ballads', 'heartbreak songs', 'melancholic music'],
        'genres': ['acoustic', 'indie', 'alternative'],
    },
    'energetic': {
        'queries': ['workout music', 'gym playlist', 'pump up songs', 'high energy'],
        'genres': ['rock', 'electronic', 'hip-hop'],
    },
    'calm': {
        'queries': ['relaxing music', 'chill songs', 'peaceful music', 'calm instrumental'],
        'genres': ['ambient', 'classical', 'lo-fi'],
    },
    'romantic': {
        'queries': ['romantic songs', 'love songs', 'romantic music'],
        'genres': ['pop', 'r-n-b', 'soul'],
    },
    'focused': {
        'queries': ['focus music', 'study music', 'concentration'],
        'genres': ['ambient', 'instrumental', 'classical'],
    }
}

# Language configurations
LANGUAGE_CONFIG = {
    'english': {
        'keywords': ['english', 'english songs', 'international'],
        'markets': ['US', 'GB', 'CA', 'AU']
    },
    'hindi': {
        'keywords': ['hindi', 'bollywood', 'hindi songs', 'desi'],
        'markets': ['IN']
    },
    'spanish': {
        'keywords': ['spanish', 'latino', 'reggaeton', 'latin'],
        'markets': ['ES', 'MX', 'AR']
    },
    'korean': {
        'keywords': ['kpop', 'korean', 'k-pop'],
        'markets': ['KR']
    },
    'japanese': {
        'keywords': ['jpop', 'japanese', 'j-pop', 'anime'],
        'markets': ['JP']
    },
    'french': {
        'keywords': ['french', 'french songs', 'chanson'],
        'markets': ['FR']
    },
    'german': {
        'keywords': ['german', 'deutsch'],
        'markets': ['DE']
    },
    'punjabi': {
        'keywords': ['punjabi', 'punjabi songs', 'bhangra'],
        'markets': ['IN']
    },
    'tamil': {
        'keywords': ['tamil', 'kollywood', 'tamil songs'],
        'markets': ['IN']
    },
    'telugu': {
        'keywords': ['telugu', 'tollywood', 'telugu songs'],
        'markets': ['IN']
    }
}

def detect_emotion_with_rekognition(image_bytes):
    """Detect emotion using AWS Rekognition"""
    response = rekognition.detect_faces(
        Image={'Bytes': image_bytes},
        Attributes=['ALL']
    )
    
    if not response['FaceDetails']:
        raise Exception("No face detected in the image")
    
    face = response['FaceDetails'][0]
    emotions = face.get('Emotions', [])
    if not emotions:
        raise Exception("No emotions detected")

    emotions_sorted = sorted(emotions, key=lambda x: x['Confidence'], reverse=True)
    dominant_emotion = emotions_sorted[0]['Type']

    emotion_scores = {
        emotion['Type']: round(emotion['Confidence'], 2)
        for emotion in emotions
    }
    
    face_attributes = {
        'age_range': face.get('AgeRange', {}),
        'gender': face.get('Gender', {}).get('Value'),
        'smile': face.get('Smile', {}).get('Value'),
        'confidence': face.get('Confidence')
    }
    
    return dominant_emotion, emotion_scores, face_attributes

def format_track(track):
    """Format track data for API response"""
    return {
        'id': track['id'],
        'name': track['name'],
        'artists': [artist['name'] for artist in track['artists']],
        'album': track['album']['name'],
        'album_image': track['album']['images'][0]['url'] if track['album']['images'] else None,
        'preview_url': track['preview_url'],
        'spotify_url': track['external_urls']['spotify'],
        'duration_ms': track['duration_ms'],
        'popularity': track['popularity']
    }

def get_tracks_by_search(mood, limit=10, language=None):
    """Get tracks using search queries with optional language filter"""
    config = MOOD_CONFIG.get(mood, MOOD_CONFIG['happy'])
    all_tracks = []
    seen_ids = set()
    
    # Get market based on language
    market = 'US'
    if language and language.lower() in LANGUAGE_CONFIG:
        market = LANGUAGE_CONFIG[language.lower()]['markets'][0]
    
    # Build search queries with language filter
    queries = config['queries'].copy()
    if language and language.lower() in LANGUAGE_CONFIG:
        lang_keywords = LANGUAGE_CONFIG[language.lower()]['keywords']
        # Add language-specific queries
        queries = [f"{q} {lang_keywords[0]}" for q in queries] + \
                  [f"{lang_keywords[0]} {q}" for q in queries[:2]]
    
    # Search using multiple queries
    for query in queries:
        try:
            results = sp.search(q=query, type='track', limit=5, market=market)
            tracks = results['tracks']['items']
            
            for track in tracks:
                if track and track['id'] not in seen_ids:
                    all_tracks.append(track)
                    seen_ids.add(track['id'])
                    
                    if len(all_tracks) >= limit:
                        return all_tracks
        except Exception as e:
            print(f"Search error for '{query}': {e}")
            continue
    
    return all_tracks

def get_tracks_from_playlists(mood, limit=10, language=None):
    """Get tracks from mood-based playlists with language filter"""
    config = MOOD_CONFIG.get(mood, MOOD_CONFIG['happy'])
    all_tracks = []
    seen_ids = set()
    
    # Get market based on language
    market = 'US'
    if language and language.lower() in LANGUAGE_CONFIG:
        market = LANGUAGE_CONFIG[language.lower()]['markets'][0]
    
    # Build playlist search queries with language
    queries = config['queries'][:2]
    if language and language.lower() in LANGUAGE_CONFIG:
        lang_keywords = LANGUAGE_CONFIG[language.lower()]['keywords']
        queries = [f"{lang_keywords[0]} {q}" for q in queries]
    
    # Search for playlists
    for query in queries:
        try:
            results = sp.search(q=query, type='playlist', limit=2, market=market)
            playlists = results['playlists']['items']
            
            for playlist in playlists:
                if not playlist:
                    continue
                    
                # Get tracks from playlist
                playlist_tracks = sp.playlist_tracks(playlist['id'], limit=10)
                
                for item in playlist_tracks['items']:
                    if item and item['track'] and item['track']['id'] not in seen_ids:
                        all_tracks.append(item['track'])
                        seen_ids.add(item['track']['id'])
                        
                        if len(all_tracks) >= limit:
                            return all_tracks
        except Exception as e:
            print(f"Playlist error: {e}")
            continue
    
    return all_tracks

def get_recommendations_by_mood(mood, limit=10, language=None):
    """Get song recommendations based on mood with optional language filter"""
    print(f"🔍 Searching for {mood} songs" + (f" in {language}" if language else ""))
    
    # Try search first
    tracks = get_tracks_by_search(mood, limit, language)
    
    # If not enough tracks, try playlists
    if len(tracks) < limit:
        print("📝 Getting more tracks from playlists...")
        playlist_tracks = get_tracks_from_playlists(mood, limit - len(tracks), language)
        tracks.extend(playlist_tracks)
    
    return tracks[:limit]

@app.route('/', methods=['GET'])
def home():
    return jsonify({
        'message': 'AWS Rekognition Emotion-Based Spotify Song Recommender API',
        'version': '4.0',
        'service': 'AWS Rekognition + Spotify',
        'features': ['Emotion Detection', 'Mood-Based Recommendations', 'Language Filtering'],
        'endpoints': {
            '/api/analyze-face': 'POST - Upload image to detect emotion and get song recommendations',
            '/api/emotions': 'GET - Get list of detectable emotions',
            '/api/moods': 'GET - Get list of available moods',
            '/api/languages': 'GET - Get list of supported languages',
            '/api/health': 'GET - Check API health and AWS connection'
        }
    })

@app.route('/api/health', methods=['GET'])
def health_check():
    try:
        rekognition.describe_collection(CollectionId='test')
    except rekognition.exceptions.ResourceNotFoundException:
        aws_status = 'connected'
    except Exception as e:
        aws_status = f'error: {str(e)}'
    
    return jsonify({
        'success': True,
        'spotify': 'connected',
        'aws_rekognition': aws_status,
        'status': 'healthy'
    })

@app.route('/api/emotions', methods=['GET'])
def get_emotions():
    return jsonify({
        'success': True,
        'emotions': list(EMOTION_TO_MOOD.keys()),
        'emotion_to_mood_mapping': EMOTION_TO_MOOD
    })

@app.route('/api/moods', methods=['GET'])
def get_moods():
    return jsonify({
        'success': True,
        'moods': list(MOOD_CONFIG.keys()),
        'mood_config': MOOD_CONFIG
    })

@app.route('/api/languages', methods=['GET'])
def get_languages():
    """Get list of supported languages"""
    return jsonify({
        'success': True,
        'count': len(LANGUAGE_CONFIG),
        'languages': list(LANGUAGE_CONFIG.keys()),
        'language_details': LANGUAGE_CONFIG
    })

@app.route('/api/analyze-face', methods=['POST'])
def analyze_face():
    """
    Analyze face emotion and recommend songs
    
    Accepts:
    - multipart/form-data: image file + optional limit, language
    - application/json: image_base64 + optional limit, language
    """
    try:
        limit = 10
        language = None
        image_bytes = None

        # Handle file upload
        if 'image' in request.files:
            image_file = request.files['image']
            if image_file.filename == '':
                return jsonify({'success': False, 'error': 'No image selected'}), 400
            
            image_bytes = image_file.read()
            
            if len(image_bytes) > 5 * 1024 * 1024:
                return jsonify({'success': False, 'error': 'Image too large (max 5MB)'}), 400
            
            limit = min(int(request.form.get('limit', 10)), 50)
            language = request.form.get('language')

        # Handle base64 image
        elif request.is_json and 'image_base64' in request.get_json():
            data = request.get_json()
            image_data = data['image_base64']
            
            if 'base64,' in image_data:
                image_data = image_data.split('base64,')[1]
            
            image_bytes = base64.b64decode(image_data)
            
            if len(image_bytes) > 5 * 1024 * 1024:
                return jsonify({'success': False, 'error': 'Image too large (max 5MB)'}), 400
            
            limit = min(int(data.get('limit', 10)), 50)
            language = data.get('language')

        else:
            return jsonify({'success': False, 'error': 'No image provided'}), 400

        # Detect emotion using AWS Rekognition
        emotion, emotion_scores, face_attributes = detect_emotion_with_rekognition(image_bytes)
        mood = EMOTION_TO_MOOD.get(emotion, 'calm')

        # Log detection results
        print(f"✅ [ Rekognition ] Detected Emotion: {emotion}, Mapped Mood: {mood}")
        print(f"📊 Confidence scores: {emotion_scores}")
        if language:
            print(f"🌍 Language filter: {language}")

        # Get song recommendations
        tracks = get_recommendations_by_mood(mood, limit, language)
        formatted_tracks = [format_track(track) for track in tracks]

        return jsonify({
            'success': True,
            'emotion_detected': emotion,
            'emotion_scores': emotion_scores,
            'face_attributes': face_attributes,
            'mood_mapped': mood,
            'language_filter': language,
            'count': len(formatted_tracks),
            'tracks': formatted_tracks
        })
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/recommend', methods=['POST'])
def recommend():
    """Direct mood-based recommendation without face detection"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400

        mood = data.get('mood', '').lower()
        limit = min(int(data.get('limit', 10)), 50)
        language = data.get('language')

        if mood not in MOOD_CONFIG:
            return jsonify({
                'success': False, 
                'error': f'Invalid mood. Choose from: {list(MOOD_CONFIG.keys())}'
            }), 400

        tracks = get_recommendations_by_mood(mood, limit, language)
        formatted_tracks = [format_track(track) for track in tracks]

        return jsonify({
            'success': True,
            'mood': mood,
            'language_filter': language,
            'count': len(formatted_tracks),
            'tracks': formatted_tracks
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

if __name__ == '__main__':
    print("🚀 Starting Emotion-Based Music Recommender API...")
    print("📍 Server: http://localhost:5000")
    print("🎵 Features: Face Emotion Detection + Mood-Based Songs + Language Filter")
    app.run(debug=True, host='0.0.0.0', port=5000)