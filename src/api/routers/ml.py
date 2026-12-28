from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from src.api.services.public_judgments import MODEL_PATH, classify_description
import joblib
import os

router = APIRouter(
    prefix="/api/ml",
    tags=["machine-learning"],
)

class ClassificationRequest(BaseModel):
    text: str | None = Field(default=None, max_length=50000, description="Case facts or issue description for text classification.")
    num_citations: int = 0
    num_words: int = 0
    num_chars: int = 0
    year: int = 2024
    readability: float = 0.0
    is_allowed: int = 0
    is_supreme_court: int = 1

class ClassificationResponse(BaseModel):
    case_type: str

@router.post("/classify", response_model=ClassificationResponse)
async def classify_case(req: ClassificationRequest):
    if req.text is not None:
        if not any(character.isalpha() for character in req.text):
            raise HTTPException(status_code=422, detail="Provide a case description with words.")
        if not MODEL_PATH.is_file():
            raise HTTPException(status_code=503, detail="The local text classifier has not been built.")
        return ClassificationResponse(case_type=classify_description(req.text))

    try:
        model_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data', 'outputs', 'svm_model.pkl'))
        if not os.path.exists(model_path):
            raise HTTPException(status_code=422, detail="Send case facts in the text field. Numeric-only classification requires the original SVM artifact.")
        
        svm_model = joblib.load(model_path)
        
        # Features must match the training script order: 
        # ["num_citations", "num_words", "num_chars", "year", "readability", "is_allowed", "is_supreme_court"]
        features = [[req.num_citations, req.num_words, req.num_chars, req.year, req.readability, req.is_allowed, req.is_supreme_court]]
        
        # Predict
        prediction = svm_model.predict(features)
        
        # We need the LabelEncoder classes, for now we return raw prediction class ID
        # Assuming 0 is Civil, 1 is Criminal etc.
        case_type = "Criminal" if prediction[0] == 1 else "Civil"
        
        return ClassificationResponse(case_type=case_type)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
