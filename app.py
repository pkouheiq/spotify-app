import streamlit as st
import pandas as pd
import zipfile  # ZIPファイルを扱うために追加
import io         # メモリ内のデータを扱うために追加

# --- アプリの基本設定 ---
st.set_page_config(
    page_title="Spotify再生履歴分析",
    layout="wide"  # 画面を広く使う
)

st.title('🎧 Spotify再生履歴分析アプリ')
st.write("Spotifyからダウンロードした `my_spotify_data.zip` ファイルをアップロードしてください。")

# --- ステップ1：ZIPファイルのアップロード ---

# 1. ZIPファイル1つを受け付けるアップローダーを設置
uploaded_zip_file = st.file_uploader(
    "ここにZIPファイルをドラッグ＆ドロップ",
    type='zip',
    accept_multiple_files=False
)

# --- ステップ2：ファイルの処理とデータ読み込み ---

# 'all_streams_df' という名前の空のデータフレームを準備
# (セッションステートを使って、アップロード後もデータを保持できるようにする)
if 'all_streams_df' not in st.session_state:
    st.session_state.all_streams_df = pd.DataFrame()

# ZIPファイルがアップロードされたら、処理を実行
if uploaded_zip_file is not None and st.session_state.all_streams_df.empty:
    all_data_list = []
    
    try:
        # st.spinner で処理中のメッセージを出す
        with st.spinner('ZIPファイルを読み込んでいます...'):
            # アップロードされたZIPファイルをメモリ上で開く
            with zipfile.ZipFile(uploaded_zip_file, 'r') as zf:
                # ZIP内の全ファイル名をリストアップ
                all_files_in_zip = zf.namelist()
                
                # 'Streaming_History_Audio' または 'Streaming_History_Video' で始まるJSONファイルだけを探す
                json_files_to_load = [f for f in all_files_in_zip if 
                                      (f.startswith('Spotify Extended Streaming History/Streaming_History_Audio_') and f.endswith('.json')) or
                                      (f.startswith('Spotify Extended Streaming History/Streaming_History_Video_') and f.endswith('.json'))]

                if not json_files_to_load:
                    st.error("ZIPファイル内に 'Streaming_History_Audio_*.json' または 'Streaming_History_Video_*.json' が見つかりませんでした。")
                else:
                    # 見つかったJSONファイルを一つずつ読み込む
                    for file_path in json_files_to_load:
                        with zf.open(file_path) as f:
                            # io.BytesIO を使ってPandasで正しく読み込む
                            bytes_data = f.read()
                            df = pd.read_json(io.BytesIO(bytes_data))
                            all_data_list.append(df)
        
        if all_data_list:
            # 読み込んだ全データを1つのデータフレームに結合
            all_streams_df_loaded = pd.concat(all_data_list, ignore_index=True)
            
            # --- ステップ3：データの前処理 ---
            with st.spinner('データを集計用に準備しています...'):
                # 必要な列が揃っているか確認
                required_cols = ['ts', 'ms_played', 'master_metadata_track_name', 'master_metadata_album_artist_name']
                if not all(col in all_streams_df_loaded.columns for col in required_cols):
                    st.error("必要な列（ts, ms_playedなど）が見つかりません。ファイルの形式が異なるようです。")
                else:
                    # タイムスタンプを日付型に変換
                    all_streams_df_loaded['ts_datetime'] = pd.to_datetime(all_streams_df_loaded['ts'])
                    # 年の列を作成
                    all_streams_df_loaded['year'] = all_streams_df_loaded['ts_datetime'].dt.year
                    
                    # 欠損値（曲名やアーティスト名が無いデータ）を補完
                    all_streams_df_loaded['master_metadata_track_name'] = all_streams_df_loaded['master_metadata_track_name'].fillna('Unknown Track')
                    all_streams_df_loaded['master_metadata_album_artist_name'] = all_streams_df_loaded['master_metadata_album_artist_name'].fillna('Unknown Artist')

                    # 処理したデータをセッションステートに保存
                    st.session_state.all_streams_df = all_streams_df_loaded
                    st.success(f"✅ 読み込み完了！ 合計 {len(st.session_state.all_streams_df)} 件の再生履歴が見つかりました。")

    except Exception as e:
        st.error(f"エラーが発生しました: {e}")
        st.error("アップロードしたZIPファイルが破損していないか、Spotifyからダウンロードしたものか確認してください。")

# --- ステップ4：フィルターの表示（データがある場合） ---

if not st.session_state.all_streams_df.empty:
    
    df = st.session_state.all_streams_df # 処理済みデータをdfとして使う
    
    st.divider() # 区切り線
    
    # 年を選択するためのフィルター（セレクトボックス）
    # 'unique()' でデータ内に存在する年だけを取得し、'sorted()' で並び替える
    year_list = sorted(df['year'].unique().tolist(), reverse=True)
    # 'all_years' に '全期間' を追加
    all_years_options = ['全期間'] + year_list 
    
    selected_year = st.selectbox(
        '分析したい年を選択してください',
        all_years_options
    )

    # --- ステップ5：分析の実行と結果の表示 ---
    
    # 選択された年に基づいて、分析対象のデータを絞り込む
    if selected_year == '全期間':
        df_to_analyze = df
        st.header('📈 全期間（合計）の再生時間 トップ100')
    else:
        df_to_analyze = df[df['year'] == selected_year]
        st.header(f'📈 {selected_year}年の再生時間 トップ100')

    # 分析処理（私たちが以前に行ったPandasの集計）
    with st.spinner('トップ100を集計中...'):
        # 1. 曲名とアーティスト名でグループ化し、再生時間(ms)を合計
        track_playtime = df_to_analyze.groupby(
            ['master_metadata_track_name', 'master_metadata_album_artist_name']
        )['ms_played'].sum().reset_index()
        
        # 2. 再生時間で降順（多い順）にソートし、上位100件を取得
        top_100_tracks = track_playtime.sort_values(by='ms_played', ascending=False).head(100)
        
        # 3. ミリ秒(ms) を 時間(hours) に変換
        top_100_tracks['再生時間 (時間)'] = top_100_tracks['ms_played'] / (1000 * 60 * 60)
        
        # 4. 表示する列を整理
        display_df = top_100_tracks[['master_metadata_track_name', 'master_metadata_album_artist_name', '再生時間 (時間)']]
        display_df.columns = ['曲名', 'アーティスト名', '再生時間 (時間)']
        
        # 5. インデックス（左端の番号）を1から始まる「順位」にする
        display_df = display_df.reset_index(drop=True)
        display_df.index = display_df.index + 1
        display_df.index.name = "順位"

    # 6. st.dataframe() で結果のテーブル（表）をWebページに表示
    st.dataframe(display_df, use_container_width=True) # use_container_width=Trueで幅いっぱいに表示

    # おまけ：アーティスト別トップ10も表示
    st.header(f'🎤 {selected_year}のアーティスト別 再生時間 トップ10')
    
    with st.spinner('アーティスト別トップ10を集計中...'):
        artist_playtime = df_to_analyze.groupby(
            'master_metadata_album_artist_name'
        )['ms_played'].sum().reset_index()
        
        top_10_artists = artist_playtime.sort_values(by='ms_played', ascending=False).head(10)
        
        top_10_artists['再生時間 (時間)'] = top_10_artists['ms_played'] / (1000 * 60 * 60)
        
        display_artists_df = top_10_artists[['master_metadata_album_artist_name', '再生時間 (時間)']]
        display_artists_df.columns = ['アーティスト名', '再生時間 (時間)']
        
        display_artists_df = display_artists_df.reset_index(drop=True)
        display_artists_df.index = display_artists_df.index + 1
        display_artists_df.index.name = "順位"

    # st.table() はシンプルな表を表示するのに便利
    st.table(display_artists_df)